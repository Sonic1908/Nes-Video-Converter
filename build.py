"""NES2 mapper 268 player and ROM builder; profile-specific NTSC and PAL video."""
from pathlib import Path
import argparse, json
from settings import Options, plan_groups, rom_groups, display_time, scene_frame, GROUP_BYTES, DPCM_BYTES, get_profile, dmc_settings
from audio_codec import resume_table
from packing import pack_video,Placement,META_FONT,META_BACKGROUND,resolve_smart
from menu_art import make_background
from menu_layout import menu_pages,palette_for

def build_rom(video_file, audio_file, output, font_file, opts=None, has_audio=True, progress=None, check_cancel=None):
 opts=opts or Options();pr=get_profile(opts);dmc_index,rate,pre=dmc_settings(opts)
 check_cancel=check_cancel or (lambda:None)
 progress=progress or (lambda *args:None)
 video=Path(video_file).read_bytes()
 if not video or len(video)%2048: raise ValueError("Malformed frames.bin")
 N=len(video)//2048
 starts,ends,chapter_groups=plan_groups(N,opts)
 G=len(starts)
 requested=opts.compression
 if requested=="smart":opts=resolve_smart(video,starts,ends,opts,has_audio,check_cancel)
 packed=opts.compression!="legacy"
 delta=opts.compression in ("delta","delta-plus")
 art=make_background(opts.menu_background) if opts.menu_background else None
 font=Path(font_file).read_bytes()
 if len(font)!=1536:raise ValueError("Font must be exactly 1536 bytes.")
 if packed:
  physical,placements,stats=pack_video(video,starts,ends,opts,has_audio,check_cancel)
  used=len(physical)
 else:
  physical=None;placements=[Placement(g,59,60) for g in range(G)];used=G;stats={}

 if has_audio:
  audio=Path(audio_file).read_bytes()
  dacs=Path(str(audio_file)+".dac").read_bytes()
  if len(audio)!=G*DPCM_BYTES or len(dacs)!=G: raise ValueError("Audio groups do not match video/scene plan.")
  meta=Path(str(audio_file)+".meta.json")
  if meta.is_file():
   m=json.loads(meta.read_text(encoding="utf-8"))
   if m.get("starts")!=starts or m.get("fps",12)!=pr.fps or m.get("dmc_index",10)!=dmc_index or m.get("preroll_bits",1024)!=pre*8 or m.get("region","ntsc")!=opts.region or m.get("sync_audio",False)!=opts.sync_audio: raise ValueError("Audio and video use different profile/scene settings.")
  elif pr.fps!=12 or dmc_index!=10 or opts.region!="ntsc" or opts.sync_audio:raise ValueError("Re-encode audio with v1.0 settings.")
 else:
  audio=bytes([0x55])*G*DPCM_BYTES
  dacs=bytes([64])*G
 # fixed bank at E000, replicated in all 64 outer 512 KiB groups.
 class Asm:
  def __init__(self):self.b=bytearray();self.labels={};self.fix=[]
  def label(self,n):self.labels[n]=0xe000+len(self.b)
  def emit(self,*v):self.b.extend(v)
  def abs(self,o,v):
   self.emit(o)
   if isinstance(v,str):self.fix.append((len(self.b),v,'abs'));self.emit(0,0)
   else:self.emit(v&255,v>>8)
  def branch(self,o,v):self.emit(o);self.fix.append((len(self.b),v,'rel'));self.emit(0)
  def finish(self):
   for p,n,k in self.fix:
    val=self.labels[n]
    if k=='abs':self.b[p:p+2]=val.to_bytes(2,'little')
    else:
     off=val-(0xe000+p+1);assert -128<=off<=127,(n,off);self.b[p]=off&255
 a=Asm();e=a.emit;A=a.abs;B=a.branch;L=a.label
 # ZP: ptr 0/1, stage 2, frame 3, group 4, ready 5, visible 6,
 # audio chunk 7, active ctrl 8, mapper select shadow 9.
 def reg(i):e(0xa9,0x40|i,0x85,9);A(0x8d,0x8000)
 def addr(v):e(0xa9,v>>8);A(0x8d,0x2006);e(0xa9,v&255);A(0x8d,0x2006)
 L('reset');e(0x78,0xd8,0xa2,0xff,0x9a,0xe8)
 for v in [0x2000,0x2001,0x4010,0x4015,0xe000,0xa001,0x6000,0x6001,0x6002,0x6003]:A(0x8e,v)
 e(0xa9,0x40);A(0x8d,0x4017)
 e(0xa9,0)
 for z in range(30):e(0x85,z)
 A(0x2c,0x2002)
 for k in range(2):L('wait'+str(k));A(0x2c,0x2002);B(0x10,'wait'+str(k))
 for i,v in enumerate([0,2,4,5,6,7,60,0]):
  reg(i);e(0xa9,v);A(0x8d,0x8001)
 e(0xa9,0);A(0x8d,0xa000)
 # clear both 2KB CHR-RAM buffers
 A(0x2c,0x2002);addr(0);e(0xa9,0,0xa2,16,0xa0,0)
 L('chr_clear');A(0x8d,0x2007);e(0xc8);B(0xd0,'chr_clear');e(0xca);B(0xd0,'chr_clear')
 # Menu uses zero-page 11=page,12=selection,13=previous,14=buttons,
 # 15=edge presses,16=row end,17=cursor tile. PPU NMI remains off in menu.
 reg(0);e(0xa9,4);A(0x8d,0x8001)
 reg(7);e(0xa6,4);A(0xbd,'meta_bank');A(0x8d,0x8001)
 A(0x2c,0x2002);addr(0);e(0xa2,0)
 for i in range(6):
  L('font_copy'+str(i));A(0xbd,0xb300+i*256);A(0x8d,0x2007);e(0xe8);B(0xd0,'font_copy'+str(i))
 if opts.start_menu:A(0x20,'draw_menu')
 else:A(0x4c,'launch')
 L('menu_loop');A(0x20,'menu_wait');A(0x20,'controller')
 # B returns to the menu that opened the scene list.
 e(0xa5,11,0xc9,1);B(0xd0,'nav');e(0xa5,15,0x29,0x40);B(0xf0,'nav')
 e(0xa5,18,0x85,11,0xa9,1,0x85,12);A(0x20,'draw_menu');A(0x4c,'menu_loop')
 L('nav');e(0xa5,15,0x29,8);B(0xf0,'down')
 e(0xa9,0);A(0x20,'cursor');e(0xa5,12);B(0xd0,'dec_sel')
 e(0xa6,11);A(0xbd,'select_counts');e(0x85,12)
 L('dec_sel');e(0xc6,12);A(0x20,'show_cursor');A(0x4c,'menu_loop')
 L('down');e(0xa5,15,0x29,4);B(0xf0,'try_confirm')
 e(0xa9,0);A(0x20,'cursor');e(0xe6,12,0xa6,11);A(0xbd,'select_counts');e(0xc5,12);B(0xd0,'down_show');e(0xa9,0,0x85,12)
 L('down_show');A(0x20,'show_cursor');A(0x4c,'menu_loop')
 L('try_confirm');e(0xa5,15,0x29,0x90);B(0xf0,'menu_loop')
 e(0xa5,11,0xc9,1);B(0xf0,'select_scene');e(0xa5,12);B(0xf0,'select_start')
 e(0xa5,11,0x85,18,0xa9,1,0x85,11,0xa9,0,0x85,12);A(0x20,'draw_menu');A(0x4c,'menu_loop')
 L('select_scene');e(0xa6,12);A(0xbd,'scene_groups');e(0x85,4);A(0x4c,'launch')
 L('select_start');e(0xa9,0,0x85,4);A(0x4c,'launch')
 # Wait for VBlank (NMI disabled), then read edge-triggered controller.
 L('menu_wait');A(0x2c,0x2002);L('menu_wait_loop');A(0x2c,0x2002);B(0x10,'menu_wait_loop');e(0x60)
 L('controller');A(0x20,'pad_sample');e(0xa5,14,0x85,21);A(0x20,'pad_sample');e(0xa5,14,0xc5,21);B(0xf0,'pad_stable');e(0xa9,0,0x85,15,0x60)
 L('pad_stable');e(0xa5,14,0x45,13,0x25,14,0x85,15,0xa5,14,0x85,13,0x60)
 L('pad_sample');e(0xa9,1);A(0x8d,0x4016);e(0xa9,0);A(0x8d,0x4016);e(0x85,14,0xa2,8)
 L('read_pad');A(0xad,0x4016);e(0x4a,0x26,14,0xca);B(0xd0,'read_pad');e(0x60)
 # Draw text/menus while rendering disabled; update only cursor in VBlank on movement.
 L('draw_menu');e(0xa9,0);A(0x8d,0x2001);A(0x8d,0x2000);A(0x2c,0x2002)
 if art:
  reg(7);e(0xa6,4);A(0xbd,'meta_bank');A(0x8d,0x8001)
  addr(0x0600);e(0xa2,0)
  for i in range(2):
   L('art_chr'+str(i));A(0xbd,0xbe00+i*256);A(0x8d,0x2007);e(0xe8);B(0xd0,'art_chr'+str(i))
  addr(0x2000);e(0xa2,0)
  for i in range(4):
   L('art_map'+str(i));A(0xbd,0xba00+i*256);A(0x8d,0x2007);e(0xe8);B(0xd0,'art_map'+str(i))
 else:
  addr(0x2000);e(0xa9,0,0xa2,4,0xa0,0)
  L('menu_clear');A(0x8d,0x2007);e(0xc8);B(0xd0,'menu_clear');e(0xca);B(0xd0,'menu_clear')
 addr(0x3f00)
 for v in (palette_for(opts)):e(0xa9,v);A(0x8d,0x2007)
 e(0xa6,11);A(0xbd,'rows_end');e(0x85,16);A(0xbd,'rows_start');e(0xaa,0xe4,16);B(0xf0,'menu_done')
 L('row_loop');A(0xbd,'row_hi');A(0x8d,0x2006);A(0xbd,'row_lo');A(0x8d,0x2006);A(0xbd,'text_lo');e(0x85,0);A(0xbd,'text_hi');e(0x85,1,0xa0,0)
 L('text_loop');e(0xb1,0,0xc9,0xff);B(0xf0,'row_done');A(0x8d,0x2007);e(0xc8);B(0xd0,'text_loop')
 L('row_done');e(0xe8,0xe4,16);B(0xd0,'row_loop')
 L('menu_done');A(0x20,'show_cursor');A(0x20,'menu_wait')
 e(0xa9,0);A(0x8d,0x2005);A(0x8d,0x2005);A(0x8d,0x2000);e(0xa9,0x0a);A(0x8d,0x2001);e(0x60)
 L('show_cursor');e(0xa9,ord(opts.menu_cursor)-32);A(0x20,'cursor')
 e(0xa9,0);A(0x8d,0x2005);A(0x8d,0x2005);A(0x8d,0x2000);e(0x60)
 L('cursor');e(0x85,17,0xa6,11);A(0xbd,'cursor_offsets');e(0x18,0x65,12,0xaa)
 A(0xbd,'cursor_hi');A(0x8d,0x2006);A(0xbd,'cursor_lo');A(0x8d,0x2006);e(0xa5,17);A(0x8d,0x2007);e(0x60)
 # Launch from frame zero. Font bank stays untouched.
 L('launch');e(0x78,0xa9,0);A(0x8d,0x2001);A(0x8d,0x2000)
 for z in (2,3,5,6,7,8,23):e(0x85,z)
 e(0xa6,4);A(0xbd,'group_reg0');A(0x8d,0x6000);A(0xbd,'group_reg1');A(0x8d,0x6001)
 reg(0);e(0xa9,0);A(0x8d,0x8001);reg(1);e(0xa9,2);A(0x8d,0x8001)
 A(0x2c,0x2002)

 # Two vertically mirrored nametables, both initially blank with zero attributes.
 for nt in [0x2000,0x2400]:
  addr(nt);e(0xa9,120,0xa2,3,0xa0,0)
  L(f'nt{nt}_full');A(0x8d,0x2007);e(0xc8);B(0xd0,f'nt{nt}_full');e(0xca);B(0xd0,f'nt{nt}_full')
  e(0xa2,192);L(f'nt{nt}_tail');A(0x8d,0x2007);e(0xca);B(0xd0,f'nt{nt}_tail')
  e(0xa9,0,0xa2,64);L(f'nt{nt}_attrs');A(0x8d,0x2007);e(0xca);B(0xd0,f'nt{nt}_attrs')
 # preload frame zero while rendering is off
 L('preload');A(0x20,'stage_load');A(0x20,'upload');e(0xa5,3);B(0xf0,'preload')
 L('enable_wait');A(0x2c,0x2002);B(0x10,'enable_wait')
 e(0xa9,0);A(0x8d,0x2005);A(0x8d,0x2005)
 e(0xa5,6,0x4a,0x09,0x80,0x85,8);A(0x8d,0x2000);e(0xa9,0x0a);A(0x8d,0x2001)
 if has_audio:A(0x20,'audio_seek')
 e(0x58)
 L('main');e(0xa5,5);B(0xd0,'main')
 if opts.playback_controls:
  A(0x20,'controller');e(0xa5,15,0x05,23,0x85,23)
  e(0xa5,2);B(0xd0,'controls_done');e(0xa5,23,0x85,15,0xa9,0,0x85,23)
  e(0xa5,15,0x29,0x60);B(0xf0,'check_pause');A(0x4c,'play_menu')
  L('check_pause');e(0xa5,15,0x29,0x10);B(0xf0,'controls_done');A(0x4c,'pause')
  L('controls_done')
 L('play_continue');e(0xa6,4,0xa5,3);A(0xdd,'group_counts');B(0xd0,'stage_next')
 e(0xe0,G-1);B(0xd0,'continue_group');A(0x4c,'the_end')
 L('continue_group');A(0x20,'group_next')
 L('stage_next');A(0x20,'stage_load');e(0xa9,1,0x85,5);A(0x4c,'main')
 if opts.playback_controls:
  L('pause');e(0x78,0xa9,0);A(0x8d,0x4015);e(0xa5,8,0x29,0x7f);A(0x8d,0x2000);e(0xa9,1,0x85,22)
  L('pause_wait');A(0x20,'menu_wait');A(0x20,'controller')
  e(0xa5,15,0x29,0x60);B(0xf0,'pause_check');A(0x4c,'play_menu')
  L('pause_check');e(0xa5,15,0x29,0x10);B(0xf0,'pause_wait')
  e(0xa9,0,0x85,22)
  if has_audio:A(0x20,'audio_resume')
  e(0xa5,8);A(0x8d,0x2000);e(0x58);A(0x4c,'play_continue')
  L('play_menu');e(0x78,0xa9,0);A(0x8d,0x4015);A(0x8d,0x4010);A(0x8d,0x2000);A(0x8d,0x2001)
  e(0x85,8,0x85,5,0x85,11,0x85,12,0x85,18,0x85,22,0x85,23)
  reg(0);e(0xa9,4);A(0x8d,0x8001)
  if opts.scenes:
   e(0xa5,15,0x29,0x40);B(0xd0,'return_main');e(0xa9,1,0x85,11)
   L('return_main')
  A(0x20,'draw_menu');A(0x20,'controller');A(0x4c,'menu_loop')
 # End after final image has been on screen for its full VBlank duration.
 L('the_end');e(0xa2,pr.stages)
 L('end_delay');A(0x20,'menu_wait');e(0xca);B(0xd0,'end_delay')
 e(0x78,0xa9,0);A(0x8d,0x4015);A(0x8d,0x4010);A(0x8d,0x2000);A(0x8d,0x2001);e(0x85,8,0x85,12,0x85,5)
 if opts.loop:
  e(0xa9,0,0x85,4);A(0x4c,'launch')
 elif opts.end_menu:
  reg(0);e(0xa9,4);A(0x8d,0x8001)
  e(0xa9,2,0x85,11);A(0x20,'draw_menu');A(0x20,'controller');A(0x4c,'menu_loop')
 else:
  L('stopped');A(0x4c,'stopped')
 # Audio and graphics share outer bank. Switch after previous group's last frame is displayed.
 L('group_next');e(0x78,0xa9,0);A(0x8d,0x4015)
 e(0xe6,4,0xa5,4,0xc9,G);B(0x90,'group_valid');e(0xa9,0,0x85,4)
 L('group_valid');e(0xa6,4);A(0xbd,'group_reg0');A(0x8d,0x6000);A(0xbd,'group_reg1');A(0x8d,0x6001)
 e(0xa9,0,0x85,2,0x85,3)
 if has_audio:A(0x20,'audio_start')
 e(0x58,0x60)
 L('audio_seek');e(0xa5,4);B(0xf0,'audio_start')
 e(0xa6,4);A(0xbd,'seek_dac');A(0x8d,0x4011);e(0xa9,0,0x85,7,0xa9,0x80|dmc_index);A(0x8d,0x4010)
 reg(6);e(0xa6,4);A(0xbd,'audio_bank');A(0x8d,0x8001);e(0xa9,pre//64);A(0x8d,0x4012);e(0xa9,255-pre//16);A(0x8d,0x4013);e(0xa9,0x10);A(0x8d,0x4015);e(0x60)
 L('audio_resume');reg(7);e(0xa6,4);A(0xbd,'meta_bank');A(0x8d,0x8001)
 e(0xa6,3,0xca);A(0xbd,0xa000);e(0x85,7)
 A(0xbd,0xa300);A(0x8d,0x4011);e(0xa9,0x80|dmc_index);A(0x8d,0x4010)
 reg(6);e(0xa6,4,0xa5,7,0x4a,0x18);A(0x7d,'audio_bank');A(0x8d,0x8001)
 e(0xa6,3,0xca);A(0xbd,0xa100);A(0x8d,0x4012);A(0xbd,0xa200);A(0x8d,0x4013);e(0xa9,0x10);A(0x8d,0x4015);e(0x60)
 L('audio_start');e(0xa9,0,0x85,7,0xa9,0x40);A(0x8d,0x4011);e(0xa9,0x80|dmc_index);A(0x8d,0x4010);A(0x20,'audio_load');e(0x60)
 L('audio_load');reg(6);e(0xa6,4,0xa5,7,0x4a,0x18);A(0x7d,'audio_bank');A(0x8d,0x8001)
 e(0xa5,7,0x29,1);B(0xf0,'sample_even');e(0xa9,64);B(0xd0,'sample_addr')
 L('sample_even');e(0xa9,0)
 L('sample_addr');A(0x8d,0x4012);e(0xa9,255);A(0x8d,0x4013);e(0xa9,0x10);A(0x8d,0x4015);e(0x60)
 L('irq');e(0x48,0x8a,0x48,0xe6,7,0xa5,7,0xc9,5);B(0xb0,'irq_stop');A(0x20,'audio_load');e(0x68,0xaa,0x68,0x40)
 L('irq_stop');e(0xa9,0);A(0x8d,0x4015);e(0x68,0xaa,0x68,0x40)
 # Copy 240 bytes from PRG bank R7 into fixed internal RAM staging ($0300)
 if packed:
  # Three metadata pages per stage: bank, address low, address high (+ RLE flag).
  L('stage_load');e(0x78);reg(7);e(0xa6,4);A(0xbd,'meta_bank');A(0x8d,0x8001)
  e(0xa9,0,0x85,0,0xa5,2,0x0a,0x18,0x65,2,0x69,0xa4,0x85,1,0xa4,3)
  e(0xb1,0,0x85,19,0xe6,1,0xb1,0,0x85,24,0xe6,1,0xb1,0,0x85,25)
  e(0xa5,19);A(0x8d,0x8001);e(0x58)
  if delta:
   e(0xa5,25);B(0x30,'packed_decode');A(0x4c,'delta_stage')
  L('packed_decode');e(0xa5,24,0x85,0,0xa5,25,0x29,0xbf,0x85,1,0xa5,25,0x29,0x40)
  B(0xd0,'rle_stage');e(0xa0,0)
  L('packed_raw');e(0xb1,0);A(0x99,0x0300);e(0xc8,0xc0,240);B(0xd0,'packed_raw');e(0x60)
  L('rle_stage');e(0xa0,0,0xa2,0)
  L('rle_packet');e(0xb1,0,0xc8,0x85,26,0x29,0x7f,0x18,0x69,1,0x85,24,0xa5,26);B(0x30,'rle_run')
  L('rle_literal');e(0xb1,0,0xc8);A(0x9d,0x0300);e(0xe8,0xc6,24);B(0xd0,'rle_literal');A(0x4c,'rle_check')
  L('rle_run');e(0xb1,0,0xc8)
  L('rle_repeat');A(0x9d,0x0300);e(0xe8,0xc6,24);B(0xd0,'rle_repeat')
  L('rle_check');e(0xe0,240);B(0xd0,'rle_packet');e(0x60)
  if delta:
   # Delta ref: absolute base bank/low/high, then offset/value pairs, $ff end.
   L('delta_stage');e(0xa5,19,0x85,27,0xa5,24,0x85,28,0x85,0,0xa5,25,0x09,0x80,0x85,29,0x85,1,0xa0,0)
   e(0xb1,0,0x85,19,0xc8,0xb1,0,0x85,24,0xc8,0xb1,0,0x85,25)
   e(0x78);reg(7);e(0xa5,19);A(0x8d,0x8001);e(0x58);A(0x20,'packed_decode')
   e(0x78);reg(7);e(0xa5,27);A(0x8d,0x8001);e(0x58,0xa5,28,0x85,0,0xa5,29,0x85,1,0xa0,3)
   L('delta_pair');e(0xb1,0,0xc9,0xff);B(0xf0,'delta_done');e(0xaa,0xc8,0xb1,0);A(0x9d,0x0300);e(0xc8);A(0x4c,'delta_pair')
   L('delta_done');e(0x60)
 else:
  L('stage_load');e(0x78);reg(7);e(0xa5,2);B(0xd0,'slot_ok');e(0xa9,59);A(0x8d,0x8001);e(0xa6,3);A(0xbd,0xa400);e(0x85,19)
  L('slot_ok');e(0xa5,19,0x4a,0x4a);A(0x8d,0x8001);e(0x58)
  e(0xa9,0,0x85,0,0xa5,19,0x29,3,0x0a,0x0a,0x0a,0x18,0x65,2,0x69,0xa0,0x85,1,0xa0,0)
  L('copy_stage');e(0xb1,0);A(0x99,0x0300);e(0xc8,0xc0,240);B(0xd0,'copy_stage');e(0x60)
 # NMI saves/restores mapper select as IRQ may have been interrupted between $8000 and $8001.
 L('nmi');e(0x48,0x8a,0x48,0x98,0x48,0xa5,9,0x48,0xa5,5);B(0xf0,'nmi_done')
 A(0x20,'upload')
 L('nmi_done');e(0x68,0x85,9);A(0x8d,0x8000);e(0x68,0xa8,0x68,0xaa,0x68,0x40)
 # Upload 3x240 CHR bytes, then 176 CHR+4 map rows,
 # then 8 map rows+64 attributes+16 palette bytes. Swap both buffers atomically.
 def copy_stage_bytes(start,end):
  for j in range(start,end):A(0xad,0x300+j);A(0x8d,0x2007)
 def ntbase(label):
  e(0xa5,6);B(0xf0,label+'one');e(0xa9,0x20);B(0xd0,label+'done')
  L(label+'one');e(0xa9,0x24);L(label+'done');e(0x85,10)
 def tile_rows(first,count,offset):
  for r in range(first,first+count):
   target=(pr.y+r)*32+pr.x
   e(0xa5,10,0x18,0x69,target>>8);A(0x8d,0x2006);e(0xa9,target&255);A(0x8d,0x2006)
   copy_stage_bytes(offset,offset+pr.cols);offset+=pr.cols
 L('upload');A(0x2c,0x2002);e(0xa5,2,0xc9,pr.stages-1);B(0xd0,'chr_stage');A(0x4c,'stage4')
 L('chr_stage');e(0xa6,2);A(0xbd,'dst_hi');A(0x8d,0x2006);A(0xbd,'dst_lo');A(0x8d,0x2006)
 copy_stage_bytes(0,pr.tail)
 e(0xa5,2,0xc9,pr.stages-2);B(0xf0,'stage3');A(0x4c,'nonlast')
 L('stage3');ntbase('nt3');tile_rows(0,pr.first_rows,pr.tail);e(0xe6,2);A(0x4c,'finish_upload')
 L('nonlast');copy_stage_bytes(pr.tail,240);e(0xe6,2);A(0x4c,'finish_upload')
 L('stage4');ntbase('nt4');tile_rows(pr.first_rows,pr.rows-pr.first_rows,0)
 e(0xa5,10,0x18,0x69,3);A(0x8d,0x2006);e(0xa9,0xc0);A(0x8d,0x2006)
 remain=(pr.rows-pr.first_rows)*pr.cols
 copy_stage_bytes(remain,remain+64)
 addr(0x3f00);copy_stage_bytes(remain+64,remain+80)
 e(0xa5,6,0x49,2,0x85,6);reg(0);e(0xa5,6);A(0x8d,0x8001);reg(1);e(0xa5,6,0x49,2);A(0x8d,0x8001)
 e(0xa5,8);B(0xf0,'ctrl_inactive');e(0xa5,6,0x4a,0x09,0x80,0x85,8)
 L('ctrl_inactive');e(0xa9,0,0x85,2,0xe6,3)
 L('finish_upload');e(0xa9,0,0x85,5);A(0x8d,0x2005);A(0x8d,0x2005);e(0xa5,8);A(0x8d,0x2000);e(0x60)
 L('dst_hi');e(*[(0x800+j*240)>>8 for j in range(5)])
 L('dst_lo');e(*[(0x800+j*240)&255 for j in range(5)])
 L('group_counts');e(*[b-a for a,b in zip(starts,ends)])
 L('group_reg0');e(*[((p.physical&1)<<2)|(p.physical&0x30) for p in placements])
 L('group_reg1');e(*[((p.physical&2)<<3)|(p.physical&0x0c) for p in placements])
 L('meta_bank');e(*[p.metadata for p in placements])
 L('audio_bank');e(*[p.audio for p in placements])
 
 L('seek_dac');a.b.extend(dacs)
 rows=[];curs=[];page_starts=[];page_ends=[];cursor_offsets=[]
 def begin_page():
  page_starts.append(len(rows));cursor_offsets.append(len(curs))
 def add_option(row,col,label,selectable=True):
  rows.append((row,col,label))
  if selectable:curs.append(0x2000+row*32+col-2)
 for page in menu_pages(opts):
  begin_page()
  for row,col,label,selectable in page:add_option(row,col,label,selectable)
  page_ends.append(len(rows))
 # Unreachable empty scene page, safe placeholder base.
 L('scene_groups');e(*(chapter_groups or [0]))
 L('select_counts');e(1+bool(opts.scenes),max(1,len(opts.scenes)),1+bool(opts.scenes))
 L('rows_start');e(*page_starts)
 L('rows_end');e(*page_ends)
 L('cursor_offsets');e(*cursor_offsets)
 addrvals=[0x2000+r*32+c for r,c,_ in rows]
 L('row_hi');e(*[v>>8 for v in addrvals]);L('row_lo');e(*[v&255 for v in addrvals])
 L('cursor_hi');e(*[v>>8 for v in curs]);L('cursor_lo');e(*[v&255 for v in curs])
 L('text_lo');lo=len(a.b);e(*([0]*len(rows)))
 L('text_hi');hi=len(a.b);e(*([0]*len(rows)))
 for i,(_,_,t) in enumerate(rows):
  ptr=0xe000+len(a.b);a.b[lo+i]=ptr&255;a.b[hi+i]=ptr>>8
  e(*[ord(c)-32 for c in t],255)


 code_size=len(a.b)
 if len(a.b)>8186: raise ValueError(f"Menu/player code too large: {len(a.b)} bytes")
 a.finish()
 a.b.extend(b"\xff"*(8186-len(a.b)))
 for name in ("nmi","reset","irq"):a.b.extend(a.labels[name].to_bytes(2,"little"))
 allocated=rom_groups(used,opts.compact)
 units=allocated*32
 header=bytes([0x4e,0x45,0x53,0x1a,units&255,0,0xc1,0x08,0x01,(units>>8)&15,0,12,1 if opts.region=="pal" else 0,0,0,0])
 unique_total=stats.get("unique_frames",0);video_payload=stats.get("video_payload",0)
 if packed:
  for g,pos in enumerate(placements):
   group=physical[pos.physical];offset=pos.metadata*8192
   group[offset+META_FONT:offset+META_FONT+len(font)]=font
   if art:group[offset+META_BACKGROUND:offset+META_BACKGROUND+len(art)]=art
   if has_audio:
    if opts.playback_controls:group[offset:offset+1024]=resume_table(audio[g*DPCM_BYTES:(g+1)*DPCM_BYTES],g,ends[g]-starts[g],opts)
    for j in range(5):
     offset=(pos.audio+j//2)*8192+(j%2)*4096;src=(g*5+j)*4081
     group[offset:offset+4081]=audio[src:src+4081]
 with open(output,"wb") as out:
  out.write(header)
  for g in range(allocated):
   check_cancel()
   group=physical[g] if packed and g<used else bytearray(b"\xff"*GROUP_BYTES)
   if not packed and g<G:
    mapping=[];records=[];seen={}
    for frame in range(starts[g],ends[g]):
     record=video[frame*2048:(frame+1)*2048]
     if opts.deduplicate and record in seen:slot=seen[record]
     else:slot=len(records);seen[record]=slot;records.append(record)
     mapping.append(slot)
    data=b"".join(records);unique_total+=len(records);video_payload+=len(data)
    if len(data)>59*8192:raise ValueError("Video bank overflow")
    group[:len(data)]=data
    offset=59*8192
    group[offset+1024:offset+1024+len(mapping)]=bytes(mapping)
    group[offset+META_FONT:offset+META_FONT+len(font)]=font
    if art:group[offset+META_BACKGROUND:offset+META_BACKGROUND+len(art)]=art
    if has_audio:
     if opts.playback_controls:group[offset:offset+1024]=resume_table(audio[g*DPCM_BYTES:(g+1)*DPCM_BYTES],g,ends[g]-starts[g],opts)
     for j in range(5):
      offset=(60+j//2)*8192+(j%2)*4096
      src=(g*5+j)*4081
      group[offset:offset+4081]=audio[src:src+4081]
   group[63*8192:]=a.b
   out.write(group);progress(g+1,allocated)
 return {"frames":N,"groups":G,"physical_groups":used,"allocated_groups":allocated,"size":Path(output).stat().st_size,
 "labels":a.labels,"chapter_groups":chapter_groups,"code_bytes":code_size,"unique_frames":unique_total,"profile":opts.profile,
 "video_payload":video_payload,"delta_stages":stats.get("delta_stages",0),"compression":opts.compression,"requested_compression":requested,"region":opts.region}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("frames");p.add_argument("audio");p.add_argument("output");p.add_argument("font")
 p.add_argument("--options");p.add_argument("--silent",action="store_true");p.add_argument("--compact",action="store_true")
 a=p.parse_args();opts=Options.load(a.options)
 if a.compact:opts.compact=True
 result=build_rom(a.frames,a.audio,a.output,a.font,opts,opts.audio and not a.silent)
 print({k:v for k,v in result.items() if k!="labels"})

if __name__=="__main__":main()
