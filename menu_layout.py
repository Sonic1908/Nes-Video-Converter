"""Single source of menu tile layout for the ROM builder and visual editor."""
from settings import get_profile,display_time,scene_frame
from menu_art import THEMES,make_background
import numpy as np

def palette_for(opts):
    if opts.menu_palette:
        try:values=tuple(int(x,16) for x in opts.menu_palette.split())
        except ValueError:raise ValueError("Enter four NES color codes in hexadecimal, e.g. 0F 30 00 10.") from None
        if len(values)!=4 or any(not 0<=x<64 or x%16==13 for x in values):raise ValueError("Use four NES color codes 00–3F (avoid xD).")
        return values
    return THEMES[opts.menu_theme] if opts.menu_background or opts.menu_theme!="classic" else (15,32,15,15)

def menu_pages(opts):
    pr=get_profile(opts)
    def main(label):
        x=opts.menu_button_col or (6 if opts.scenes else max(2,(32-len(label))//2))
        rows=[]
        if opts.title:rows.append((opts.menu_title_row,(32-len(opts.title))//2,opts.title,False))
        rows.append((opts.menu_button_row,x,label,True))
        if opts.scenes:rows.append((opts.menu_button_row+opts.menu_gap,opts.menu_button_col or 6,opts.scene_label,True))
        return rows
    chapters=[]
    for i,s in enumerate(opts.scenes):
        row=opts.menu_scene_row+2*i
        chapters.extend([(row,2,s.name,True),(row+1,3,display_time(scene_frame(s.time,pr.fps),pr.fps),False)])
    pages=[main(opts.start_label),chapters,main(opts.replay_label)]
    for page in pages:
        used=set()
        for r,c,label,selectable in page:
            if r<1 or r>28 or c<(2 if selectable else 0) or c+len(label)>32:raise ValueError("Menu text or cursor is outside the safe tile grid.")
            cells={(r,j) for j in range(c-2 if selectable else c,c+len(label))}
            if used&cells:raise ValueError("Menu text rows overlap.")
            used|=cells
    return pages

def render_menu(opts,font,page=0,selection=0):
    """Render exact CHR/font and nametable, including cursor, at 256x240."""
    from video_codec import _RGB_PAL
    font=bytes(font)
    if len(font)!=1536:raise ValueError("Font must be 1536 bytes.")
    tiles=np.zeros((128,16),np.uint8);tiles[:96]=np.frombuffer(font,np.uint8).reshape(96,16)
    nt=np.zeros((30,32),np.uint8)
    if opts.menu_background:
        art=make_background(opts.menu_background)
        nt[:]=np.frombuffer(art[:960],np.uint8).reshape(30,32)
        tiles[96:]=np.frombuffer(art[1024:],np.uint8).reshape(32,16)
    selected=0
    for r,c,label,selectable in menu_pages(opts)[page]:
        nt[r,c:c+len(label)]=[ord(t)-32 for t in label]
        if selectable:
            if selected==selection:nt[r,c-2]=ord(opts.menu_cursor)-32
            selected+=1
    colors=np.unpackbits(tiles[:,:8,None],axis=2)|(np.unpackbits(tiles[:,8:,None],axis=2)<<1)
    rgb=_RGB_PAL[np.array(palette_for(opts),np.uint8)[colors[nt]]]
    return rgb.transpose(0,2,1,3,4).reshape(240,256,3).astype(np.uint8)
