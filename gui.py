"""NES Video Converter 1.0 — Tkinter desktop frontend."""
import json, multiprocessing, os, queue, shutil, subprocess, threading, time, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
import numpy as np
from settings import *
from converter import convert, preview, preview_clip, probe_video, trim_range, resource_path, app_dir, creationflags, Cancelled
from font_tools import generate_font
from project import save_project, load_project, plan_batch, PATH_KEYS
from packing import estimate_rom
from checkpoint import default_job,read_job
from rom_report import save_report
from scene_detect import detect_scenes
from i18n import tr
from acceleration import available_gpu
from presets import PRESETS,apply_preset,recommend,compare
from menu_layout import render_menu
from diagnostics import find_program,verify_rom,check_release,RELEASES
from PIL import Image,ImageTk
import webbrowser
from release_tools import data_dir,JobSpec,validate_queue,record_history,history,load_profiles,save_profile,get_profile_saved,delete_profile
from checkpoint import atomic_json
from tkinter import simpledialog



def config_path():
    return data_dir()/"settings.json"

def fmt_time(value):
    if value is None:return "Calculating…"
    secs=max(0,int(value))
    return f"{secs//3600}:{secs//60%60:02}:{secs%60:02}" if secs>=3600 else f"{secs//60}:{secs%60:02}"

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"NES Video Converter v{VERSION}")
        self.geometry("950x810");self.minsize(890,700)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.events=queue.Queue();self.cancel_event=None;self.pause_event=None;self.running=False
        self.preview_running=False;self.preview_images=None;self.preview_photo=None
        self.current_rom=None;self.latest_report=None;self.recovery_override=None;self.close_after=False
        cfg={}
        try:cfg=json.loads(config_path().read_text(encoding="utf-8"))
        except (OSError,ValueError):pass
        self.var={}
        self.queue_jobs=[];self.queue_states=[];self.queue_tree=None;self.queue_window=None
        self.setup_complete=bool(cfg.get("setup_complete",False))
        self.simple_mode=tk.StringVar(value=cfg.get("mode","advanced" if cfg else "simple"))
        self.simple_preset=tk.StringVar(value="balanced")
        self.simple_audio=tk.BooleanVar(value=True);self.simple_region=tk.StringVar(value="ntsc")
        self.simple_smart=tk.BooleanVar(value=False)
        defaults={"input":"","output":str(Path.home()/"output.nes"),"font":str(resource_path("font.bin")),"temp":"","mesen":cfg.get("mesen",""),"workers":"auto","aspect":"stretch","title":"","start_label":"START","replay_label":"PLAY AGAIN?","scene_time":"","scene_name":"","preview_time":"1.0","preview_mode":"NES","profile":"classic","audio_quality":"standard","quality":"balanced","trim_start":"0","trim_end":"","compression":"packed","region":"ntsc","dither":"0","brightness":"0","contrast":"1","saturation":"1","gain_db":"0","menu_background":"","menu_theme":"classic","subtitle_file":"","backend":"cpu","language":cfg.get("language","en")}
        defaults.update({k:str(getattr(Options(),k)) for k in ("menu_title_row","menu_button_row","menu_button_col","menu_gap","menu_scene_row","scene_label","menu_cursor","menu_palette","video_palette","subtitle_color","subtitle_position","subtitle_lines","audio_offset_ms","audio_filter")})
        defaults["preset"]="balanced"
        self.analysis_running=False
        for k,v in defaults.items():self.var[k]=tk.StringVar(value=v)
        for k,v in {"audio":True,"start_menu":True,"end_menu":True,"compact":False,"keep_temp":False,"deduplicate":True,"playback_controls":True,"normalize":True,"loop":False,"sync_audio":True,"recover":True,"dark":bool(cfg.get("dark",False))}.items():self.var[k]=tk.BooleanVar(value=v)
        self.scenes=[]
        self.timeline_running=False;self.timeline_snapshot=None
        self.build_ui()
        self.after(80,self.process_events)
        self.refresh_memory();self.apply_language();self.apply_theme();self.enable_drop()
        self.change_mode(save=False)
        try:
            self.app_icon=tk.PhotoImage(file=str(resource_path("app_icon.png")));self.iconphoto(True,self.app_icon)
        except (OSError,tk.TclError):pass
        if not self.setup_complete:self.after(350,self.setup_wizard)


    def browse(self,key,mode="open",types=None):
        if mode=="save":path=filedialog.asksaveasfilename(defaultextension=".nes",filetypes=types or [("NES ROM","*.nes")])
        elif mode=="dir":path=filedialog.askdirectory()
        else:path=filedialog.askopenfilename(filetypes=types or [("All files","*.*")])
        if not path:return
        self.var[key].set(path)
        if key=="input":self.select_input(path)
        if key=="mesen":self.save_config()

    def select_input(self,path):
        self.var["input"].set(path)
        self.var["output"].set(str(Path(path).with_suffix(".nes")))
        self.preview_images=None
        self.preview_label.configure(image="",text=self.t("Select a time and click Preview."),width=32,height=10)
        self.var["preview_time"].set("0.0")
        self.timeline_snapshot=None;self.recovery_override=None

    def path_row(self,parent,r,label,key,command):
        ttk.Label(parent,text=label,width=20).grid(row=r,column=0,sticky="w",pady=4)
        entry=ttk.Entry(parent,textvariable=self.var[key]);entry.grid(row=r,column=1,sticky="ew",padx=5,pady=4)
        if key=="input":self.input_entry=entry
        ttk.Button(parent,text="Browse…",command=command).grid(row=r,column=2,sticky="e",pady=4)
        parent.columnconfigure(1,weight=1)

    def build_ui(self):
        style=ttk.Style(self)
        if "clam" in style.theme_names():style.theme_use("clam")
        style.configure("Header.TLabel",font=("Segoe UI",18,"bold"))
        style.configure("Run.TButton",font=("Segoe UI",10,"bold"),padding=(12,8))
        style.configure("Info.TLabel",foreground="#536579")
        style.configure("Stage.TLabel",font=("Segoe UI",10,"bold"))
        style.configure("NES.Horizontal.TProgressbar",background="#247d57",troughcolor="#d5dce0",bordercolor="#a7b5bd",lightcolor="#247d57",darkcolor="#247d57")
        root=ttk.Frame(self,padding=12);root.pack(fill="both",expand=True)
        root.columnconfigure(0,weight=1);root.rowconfigure(2,weight=1)
        header=ttk.Frame(root);header.grid(row=0,column=0,sticky="ew",pady=(0,8))
        ttk.Label(header,text="NES Video Converter",style="Header.TLabel").pack(side="left")
        ttk.Label(header,text=f"v{VERSION}   •   Mapper 268 / COOLBOY",style="Info.TLabel").pack(side="right")
        ttk.Checkbutton(header,text="Dark",variable=self.var["dark"],command=self.change_preferences).pack(side="right",padx=6)
        mode=ttk.Combobox(header,textvariable=self.simple_mode,values=["simple","advanced"],state="readonly",width=10);mode.pack(side="right",padx=4);mode.bind("<<ComboboxSelected>>",lambda _:self.change_mode())
        lang=ttk.Combobox(header,textvariable=self.var["language"],values=["en","es"],state="readonly",width=4);lang.pack(side="right",padx=4);lang.bind("<<ComboboxSelected>>",lambda _:self.change_preferences())
        source=ttk.Frame(root);source.grid(row=1,column=0,sticky="ew")
        self.path_row(source,0,"Input video","input",lambda:self.browse("input",types=[("Video","*.mp4 *.webm *.mkv *.avi *.mov *.mpeg *.gif"),("All files","*.*")]))
        self.path_row(source,1,"Output ROM (.nes)","output",lambda:self.browse("output","save"))
        tabs=ttk.Notebook(root);tabs.grid(row=2,column=0,sticky="nsew",pady=10)
        self.tabs=tabs;self.scroll_canvases=[]
        quality_page,quality=self.scroll_tab(tabs);adjust=ttk.Frame(tabs,padding=8);timeline=ttk.Frame(tabs,padding=8);workflow_page,workflow=self.scroll_tab(tabs)
        main=ttk.Frame(tabs,padding=10);menus=ttk.Frame(tabs,padding=10);advanced=ttk.Frame(tabs,padding=10);logtab=ttk.Frame(tabs,padding=10)
        tabs.add(main,text="Conversion");tabs.add(quality_page,text="Quality & trim");tabs.add(menus,text="Menus & scenes");tabs.add(adjust,text="Image & sound");tabs.add(timeline,text="Timeline & size");tabs.add(workflow_page,text="Playback & jobs");tabs.add(advanced,text="Tools");tabs.add(logtab,text="Process log")
        self.build_main(main);self.build_quality(quality);self.build_menus(menus);self.build_adjust(adjust);self.build_timeline(timeline);self.build_workflow(workflow);self.build_tools(advanced);self.build_log(logtab)
        self.simple_panel=ttk.Frame(root,padding=12);self.simple_panel.grid(row=2,column=0,sticky="nsew",pady=10)
        self.build_simple(self.simple_panel);self.simple_panel.grid_remove()

        progress=ttk.LabelFrame(root,text="Conversion progress",padding=8);progress.grid(row=3,column=0,sticky="ew")
        row=ttk.Frame(progress);row.pack(fill="x")
        self.stage=ttk.Label(row,text="Ready",style="Stage.TLabel");self.stage.pack(side="left")
        self.percent=ttk.Label(row,text="0.0%");self.percent.pack(side="right")
        self.bar=ttk.Progressbar(progress,maximum=100,mode="determinate",style="NES.Horizontal.TProgressbar");self.bar.pack(fill="x",pady=6)
        self.details=ttk.Label(progress,text="Select a video to begin.",style="Info.TLabel");self.details.pack(anchor="w")
        actions=ttk.Frame(root);actions.grid(row=4,column=0,sticky="ew",pady=(10,0))
        self.start_btn=ttk.Button(actions,text="Convert to NES",command=self.start,style="Run.TButton");self.start_btn.pack(side="left")
        self.batch_btn=ttk.Button(actions,text="Batch…",command=self.start_batch);self.batch_btn.pack(side="left",padx=(8,0))
        self.pause_btn=ttk.Button(actions,text="Pause",command=self.toggle_pause,state="disabled");self.pause_btn.pack(side="left",padx=(8,0))
        self.cancel_btn=ttk.Button(actions,text="Cancel",command=self.cancel,state="disabled");self.cancel_btn.pack(side="left",padx=8)
        self.queue_btn=ttk.Button(actions,text="Queue…",command=self.show_queue);self.queue_btn.pack(side="left",padx=3)
        self.history_btn=ttk.Button(actions,text="History…",command=self.show_history);self.history_btn.pack(side="left",padx=3)
        self.mesen_btn=ttk.Button(actions,text="Open ROM in Mesen",command=self.open_mesen,state="disabled");self.mesen_btn.pack(side="right")

    def build_simple(self,panel):
        panel.columnconfigure(0,weight=1)
        header=ttk.Frame(panel);header.pack(fill="x",pady=(0,10))
        try:
            self.simple_icon=ImageTk.PhotoImage(Image.open(resource_path("app_icon.png")).resize((76,76),Image.Resampling.NEAREST),master=self)
            ttk.Label(header,image=self.simple_icon).pack(side="left",padx=(0,15))
        except OSError:pass
        col=ttk.Frame(header);col.pack(side="left",fill="both")
        ttk.Label(col,text="Convert a video to NES",style="Header.TLabel").pack(anchor="w")
        ttk.Label(col,text="Choose a preset, select audio and click Convert to NES.",style="Info.TLabel",wraplength=650).pack(anchor="w",pady=6)
        presets=ttk.LabelFrame(panel,text="Conversion presets",padding=10);presets.pack(fill="x")
        for name,title,info in (
            ("fast","Fast","Quick encoding · Classic / Packed"),
            ("balanced","Balanced","Recommended · Classic / Packed"),
            ("quality","Quality","More detail · Wide / Enhanced"),
            ("small-rom","Small-ROM","Smaller ROMs · Delta+ experimental")):
            r=ttk.Frame(presets);r.pack(fill="x",pady=3)
            ttk.Radiobutton(r,text=title,value=name,variable=self.simple_preset).pack(side="left",padx=3)
            ttk.Label(r,text=info,style="Info.TLabel").pack(side="left",padx=12)
        row=ttk.Frame(panel);row.pack(fill="x",pady=(12,4))
        ttk.Checkbutton(row,text="Include audio when available",variable=self.simple_audio).pack(side="left")
        ttk.Label(row,text="TV region").pack(side="left",padx=(18,3))
        ttk.Combobox(row,textvariable=self.simple_region,values=["ntsc","pal"],state="readonly",width=8).pack(side="left")
        ttk.Checkbutton(panel,text="Smart compression (experimental)",variable=self.simple_smart).pack(anchor="w",pady=4)
        ttk.Label(panel,text="Advanced mode retains independent custom settings, menus, scenes and subtitles.",style="Info.TLabel",wraplength=800).pack(anchor="w",pady=5)
        row=ttk.Frame(panel);row.pack(fill="x",pady=5)
        ttk.Button(row,text="Setup…",command=self.setup_wizard).pack(side="left",padx=3)
        ttk.Button(row,text="About…",command=self.about).pack(side="left",padx=3)

    def change_mode(self,save=True):
        if self.simple_mode.get()=="simple":
            self.tabs.grid_remove();self.simple_panel.grid()
        else:
            self.simple_panel.grid_remove();self.tabs.grid()
        if save:self.save_config()

    def job_options(self):
        if self.simple_mode.get()!="simple":return self.options()
        o=Options(audio=self.simple_audio.get(),region=self.simple_region.get(),sync_audio=True,workers="auto",aspect="fit")
        o=apply_preset(o,self.simple_preset.get())
        if self.simple_smart.get():o.compression="smart"
        return validate_options(o)

    def setup_wizard(self):
        if self.running:return
        if getattr(self,"wizard",None) and self.wizard.winfo_exists():self.wizard.lift();return
        from converter import find_tool
        w=tk.Toplevel(self);self.wizard=w;w.title(self.t("First-run setup"));w.geometry("640x400")
        outer=ttk.Frame(w,padding=16);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text=self.t("First-run setup"),style="Header.TLabel").pack(anchor="w")
        ttk.Label(outer,text=self.t("Checking local conversion tools and recommended resources."),wraplength=580,style="Info.TLabel").pack(anchor="w",pady=8)
        details=ttk.Label(outer,justify="left",wraplength=580);details.pack(anchor="w",pady=4)
        f=find_tool("ffmpeg",False);fp=find_tool("ffprobe",False)
        mesen=find_program("Mesen",[app_dir(),app_dir()/"Mesen",Path.home()/"Downloads"]) or self.var["mesen"].get()
        total,available=memory_info();fmt=lambda n:f"{n/1024**3:.1f} GiB" if n is not None else "?"
        msg=f"FFmpeg: {f or self.t('Not found')}\nFFprobe: {fp or self.t('Not found')}\nMesen: {mesen or self.t('Optional / not found')}\nRAM: {fmt(total)} · {fmt(available)} available\nCPU: {os.cpu_count() or 1} · {self.t('Recommended workers')}: {choose_workers('auto')}"
        details.configure(text=msg)
        gpu_label=ttk.Label(outer,text=self.t("Checking CUDA…"),style="Info.TLabel");gpu_label.pack(anchor="w",pady=4)
        # Probe CUDA without blocking the GUI.
        def probe():self.events.put(("wizard_gpu",(gpu_label,available_gpu())))
        threading.Thread(target=probe,daemon=True).start()
        ttk.Label(outer,text=self.t("FFmpeg is required. Use the executable next to the app or install it on PATH. CPU is recommended for the stable path."),wraplength=580,style="Info.TLabel").pack(anchor="w",pady=6)
        def done(apply):
            if apply:
                self.var["workers"].set("auto");self.var["backend"].set("cpu")
                if mesen:self.var["mesen"].set(mesen)
            self.setup_complete=True;self.save_config();w.destroy()
        r=ttk.Frame(outer);r.pack(side="bottom",fill="x")
        ttk.Button(r,text=self.t("Use recommendations"),command=lambda:done(True)).pack(side="left")
        ttk.Button(r,text=self.t("Skip"),command=lambda:done(False)).pack(side="right")
        w.protocol("WM_DELETE_WINDOW",lambda:done(False))

    def about(self):
        messagebox.showinfo(self.t("About…"),f"NES Video Converter v{VERSION}\nSonic1908 / NES Video Converter\nMapper 268 / COOLBOY · NES 2.0\nFont: Daniel Hepper, public domain.\nSee NOTICE.txt for credits and dependency licensing.\n{RELEASES}")

    def profile_manager(self):
        if self.running:return
        w=tk.Toplevel(self);w.title(self.t("Saved profiles…"));w.geometry("550x360")
        frame=ttk.Frame(w,padding=12);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text=self.t("Save or restore complete conversion settings (including scenes).")).pack(anchor="w",pady=4)
        tree=ttk.Treeview(frame,columns=("profile","storage"),show="tree headings",height=7)
        tree.heading("#0",text=self.t("Name"));tree.column("#0",width=170)
        tree.heading("profile",text=self.t("Profile"));tree.column("profile",width=100)
        tree.heading("storage",text=self.t("Storage"));tree.column("storage",width=120)
        tree.pack(fill="both",expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            for name,o in sorted(load_profiles().items()):
                if isinstance(o,dict):tree.insert("","end",text=name,values=(o.get("profile",""),o.get("compression","")))
        def selected():return tree.item(tree.selection()[0],"text") if tree.selection() else None
        def save():
            try:
                opts=self.options();name=simpledialog.askstring(self.t("Saved profiles…"),self.t("Profile name"),parent=w)
                if not name:return
                if name.strip() in load_profiles() and not messagebox.askyesno(self.t("Saved profiles…"),self.t("Replace this profile?"),parent=w):return
                save_profile(name,opts);refresh()
            except (ValueError,OSError) as exc:messagebox.showerror(self.t("Saved profiles…"),str(exc),parent=w)
        def load():
            name=selected()
            if not name:return
            try:
                o=get_profile_saved(name)
                for key,val in vars(o).items():
                    if key in self.var:self.var[key].set(val)
                self.scenes=list(o.scenes);self.refresh_scenes();self.recovery_override=None;self.simple_mode.set("advanced");self.change_mode();w.destroy()
            except (ValueError,OSError,KeyError,TypeError) as exc:messagebox.showerror(self.t("Saved profiles…"),str(exc),parent=w)
        def remove():
            name=selected()
            if name and messagebox.askyesno(self.t("Saved profiles…"),self.t("Remove selected profile?"),parent=w):
                try:delete_profile(name);refresh()
                except OSError as exc:messagebox.showerror(self.t("Saved profiles…"),str(exc),parent=w)
        row=ttk.Frame(frame);row.pack(fill="x",pady=5)
        for label,fn in (("Save current",save),("Load",load),("Remove",remove)):
            ttk.Button(row,text=self.t(label),command=fn).pack(side="left",padx=4)
        refresh()

    def snapshot_job(self,source=None,output=None,opts=None,checkpoint=None):
        return JobSpec.snapshot(source or self.var["input"].get(),output or self.var["output"].get(),opts or self.job_options(),
          self.var["font"].get(),self.var["temp"].get().strip() or None,self.var["keep_temp"].get(),self.var["recover"].get(),checkpoint)

    def refresh_queue(self):
        if self.queue_tree is None or not self.queue_tree.winfo_exists():return
        self.queue_tree.delete(*self.queue_tree.get_children())
        for i,(j,status) in enumerate(zip(self.queue_jobs,self.queue_states)):
            self.queue_tree.insert("","end",iid=str(i),values=(j.source.name,j.output.name,j.options.profile,j.options.compression,self.t(status)))
        for b in getattr(self,"queue_controls",[]):b.configure(state="disabled" if self.running else "normal")

    def enqueue_current(self):
        if self.running:return
        try:
            j=self.snapshot_job()
            validate_queue([*self.queue_jobs,j]);self.queue_jobs.append(j);self.queue_states.append("Pending");self.refresh_queue()
        except (OSError,ValueError) as exc:messagebox.showerror(self.t("Queue…"),str(exc))

    def run_queue(self):
        if self.running or self.preview_running:return
        ids=[i for i,s in enumerate(self.queue_states) if s!="Completed"]
        if not ids:messagebox.showinfo(self.t("Queue…"),self.t("No pending jobs."));return
        try:self.launch_jobs([self.queue_jobs[i] for i in ids],queue_ids=ids)
        except (ValueError,OSError) as exc:messagebox.showerror(self.t("Queue…"),str(exc))

    def show_queue(self):
        if self.queue_window and self.queue_window.winfo_exists():self.queue_window.lift();return
        w=tk.Toplevel(self);self.queue_window=w;w.title(self.t("Queue…"));w.geometry("850x390")
        box=ttk.Frame(w,padding=12);box.pack(fill="both",expand=True)
        ttk.Label(box,text=self.t("Each job keeps its own settings. Add your current video, change settings, then add another."),wraplength=800).pack(anchor="w",pady=(0,10))
        cols=("source","output","profile","storage","status")
        self.queue_tree=ttk.Treeview(box,columns=cols,show="headings",height=8)
        for k,label,width in zip(cols,("Input video","Output ROM (.nes)","Profile","Storage","Status"),(210,210,105,120,100)):
            self.queue_tree.heading(k,text=self.t(label));self.queue_tree.column(k,width=width)
        self.queue_tree.pack(fill="both",expand=True)
        def remove():
            if self.running:return
            for i in sorted([int(i) for i in self.queue_tree.selection()],reverse=True):
                self.queue_jobs.pop(i);self.queue_states.pop(i)
            self.refresh_queue()
        def clear():
            if self.running:return
            keep=[(j,s) for j,s in zip(self.queue_jobs,self.queue_states) if s!="Completed"]
            self.queue_jobs[:]=[x[0] for x in keep];self.queue_states[:]=[x[1] for x in keep];self.refresh_queue()
        def edit():
            if self.running or not self.queue_tree.selection():return
            j=self.queue_jobs[int(self.queue_tree.selection()[0])]
            self.simple_mode.set("advanced");self.change_mode()
            self.select_input(str(j.source));self.var["output"].set(str(j.output));self.var["font"].set(str(j.font));self.var["temp"].set(j.temp or "")
            self.var["keep_temp"].set(j.keep);self.var["recover"].set(j.recover)
            for key,val in vars(j.options).items():
                if key in self.var:self.var[key].set(val)
            self.scenes=list(j.options.scenes);self.refresh_scenes();w.destroy()
        row=ttk.Frame(box);row.pack(fill="x",pady=8);self.queue_controls=[]
        for title,fn in (("Add current job",self.enqueue_current),("Load settings",edit),("Remove",remove),("Clear completed",clear),("Run queue",self.run_queue)):
            b=ttk.Button(row,text=self.t(title),command=fn);b.pack(side="left",padx=3);self.queue_controls.append(b)
        self.refresh_queue()

    def show_history(self):
        w=tk.Toplevel(self);w.title(self.t("History…"));w.geometry("850x420")
        frame=ttk.Frame(w,padding=10);frame.pack(fill="both",expand=True)
        rows=history();cols=("date","source","output","status","size")
        tree=ttk.Treeview(frame,columns=cols,show="headings",height=11)
        for k,label,width in zip(cols,("Date","Input video","Output ROM (.nes)","Status","Size"),(185,200,200,100,95)):
            tree.heading(k,text=self.t(label));tree.column(k,width=width)
        for i,r in enumerate(rows):
            if not isinstance(r,dict):continue
            tree.insert("","end",iid=str(i),values=(r.get("date",""),Path(r.get("source","")).name,Path(r.get("output","")).name,self.t(r.get("status","")),f"{r['bytes']/1024**2:.2f} MiB" if isinstance(r.get("bytes"),int) else "—"))
        tree.pack(fill="both",expand=True)
        def details():
            if tree.selection():messagebox.showinfo(self.t("History…"),json.dumps(rows[int(tree.selection()[0])],indent=2,ensure_ascii=False),parent=w)
        def launch():
            if self.running or not tree.selection():return
            path=Path(rows[int(tree.selection()[0])].get("output",""))
            if not path.is_file():messagebox.showerror(self.t("History…"),self.t("ROM file not found."),parent=w);return
            self.current_rom=path;self.mesen_btn.configure(state="normal");self.open_mesen()
        row=ttk.Frame(frame);row.pack(fill="x",pady=8)
        ttk.Button(row,text=self.t("Details"),command=details).pack(side="left",padx=4)
        ttk.Button(row,text=self.t("Open ROM in Mesen"),command=launch).pack(side="left",padx=4)
        ttk.Label(row,text=self.t("Last 200 conversions, stored locally."),style="Info.TLabel").pack(side="right")

    def scroll_tab(self,notebook):
        page=ttk.Frame(notebook)
        canvas=tk.Canvas(page,highlightthickness=0,borderwidth=0)
        bar=ttk.Scrollbar(page,orient="vertical",command=canvas.yview)
        inner=ttk.Frame(canvas,padding=6)
        window=canvas.create_window((0,0),window=inner,anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left",fill="both",expand=True);bar.pack(side="right",fill="y")
        inner.bind("<Configure>",lambda _:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda event:canvas.itemconfigure(window,width=event.width))
        canvas.bind("<MouseWheel>",lambda event:canvas.yview_scroll(-int(event.delta/120),"units"))
        self.scroll_canvases.append(canvas)
        return page,inner

    def t(self,text):return tr(text,self.var["language"].get())

    def change_preferences(self):
        self.apply_language();self.apply_theme();self.save_config()

    def apply_language(self):
        def walk(widget):
            try:
                label=widget.cget("text")
                if label:widget.configure(text=self.t(label))
            except tk.TclError:pass
            for child in widget.winfo_children():walk(child)
        walk(self)
        for tab in self.tabs.tabs():self.tabs.tab(tab,text=self.t(self.tabs.tab(tab,"text")))
        self.scene_tree.heading("time",text=self.t("Time"))
        self.scene_tree.heading("name",text=self.t("Scene name"))

    def apply_theme(self):
        dark=self.var["dark"].get();bg="#20242b" if dark else "#d9d9d9";fg="#e7ecf1" if dark else "#151a21"
        field="#303844" if dark else "#ffffff";active="#3a5064" if dark else "#c9d9eb"
        style=ttk.Style(self);self.configure(bg=bg)
        for canvas in self.scroll_canvases:canvas.configure(bg=bg)
        style.configure(".",background=bg,foreground=fg,fieldbackground=field)
        for name in ("TFrame","TLabel","TLabelframe","TLabelframe.Label","TCheckbutton","TNotebook","TNotebook.Tab","TButton","TEntry","TCombobox","TSpinbox","Treeview","Treeview.Heading","TScale"):
            style.configure(name,background=bg,foreground=fg,fieldbackground=field)
        for name in ("TButton","TCheckbutton","TNotebook.Tab","TCombobox","TSpinbox"):
            style.map(name,background=[("active",active),("selected",active)],foreground=[("disabled","#82909d")])
        style.map("TCombobox",fieldbackground=[("readonly",field)],foreground=[("readonly",fg)])
        style.configure("Info.TLabel",foreground="#a9bfd4" if dark else "#536579",background=bg)
        style.configure("Header.TLabel",background=bg,foreground=fg);style.configure("Stage.TLabel",background=bg,foreground=fg)
        style.configure("Treeview",background=field,fieldbackground=field,foreground=fg);style.map("Treeview",background=[("selected",active)],foreground=[("selected",fg)])
        self.log_text.configure(bg=field,fg=fg,insertbackground=fg)

    def enable_drop(self):
        try:
            from tkinterdnd2 import TkinterDnD,DND_FILES
            TkinterDnD._require(self)
            self.input_entry.drop_target_register(DND_FILES)
            self.input_entry.dnd_bind("<<Drop>>",self.drop_video)
        except (ImportError,tk.TclError,RuntimeError,AttributeError):pass

    def drop_video(self,event):
        if self.running:return
        paths=self.tk.splitlist(event.data)
        if paths and Path(paths[0]).is_file():self.select_input(paths[0])

    def build_workflow(self,tab):
        sub=ttk.LabelFrame(tab,text="Subtitles and playback",padding=8);sub.pack(fill="x")
        self.path_row(sub,0,"Subtitle file (.srt)","subtitle_file",lambda:self.browse("subtitle_file",types=[("SubRip","*.srt"),("All files","*.*")]))
        ttk.Button(sub,text="Clear subtitles",command=lambda:self.var["subtitle_file"].set("")).grid(row=1,column=2,sticky="e")
        ttk.Checkbutton(sub,text="Loop playback (overrides end menu)",variable=self.var["loop"]).grid(row=1,column=0,columnspan=2,sticky="w")
        ttk.Checkbutton(sub,text="Adjust audio for actual TV cadence",variable=self.var["sync_audio"]).grid(row=2,column=0,columnspan=2,sticky="w",pady=4)
        ttk.Label(sub,text="Subtitles are rasterized inside the NES frame; long text is shortened.",style="Info.TLabel",wraplength=750).grid(row=3,column=0,columnspan=3,sticky="w")
        r=ttk.Frame(sub);r.grid(row=4,column=0,columnspan=3,sticky="ew",pady=4)
        for label,key,values in (("Color","subtitle_color",("white","yellow","cyan")),("Position","subtitle_position",("top","bottom")),("Lines","subtitle_lines",("1","2"))):
            ttk.Label(r,text=label).pack(side="left",padx=(0,4));ttk.Combobox(r,textvariable=self.var[key],values=values,state="readonly",width=7).pack(side="left",padx=(0,8))
        ttk.Label(r,text="Audio offset (ms)").pack(side="left",padx=4)
        ttk.Spinbox(r,textvariable=self.var["audio_offset_ms"],from_=-2000,to=2000,increment=50,width=7).pack(side="left")
        perf=ttk.LabelFrame(tab,text="Recovery and performance",padding=8);perf.pack(fill="x",pady=8)
        row=ttk.Frame(perf);row.pack(fill="x")
        ttk.Label(row,text="Graphics backend").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["backend"],values=["cpu","auto","gpu"],state="readonly",width=8).pack(side="left",padx=6)
        ttk.Label(row,text="CPU / auto / GPU: CUDA is optional and experimental.",style="Info.TLabel").pack(side="left")
        ttk.Checkbutton(perf,text="Keep resumable conversion checkpoints",variable=self.var["recover"]).pack(anchor="w",pady=4)
        row=ttk.Frame(perf);row.pack(fill="x")
        ttk.Button(row,text="Load recovery job…",command=self.load_recovery).pack(side="left",padx=3)
        ttk.Button(row,text="Export ROM report…",command=self.export_report).pack(side="left",padx=3)
        ttk.Label(perf,text="Keep temporary files on success only if enabled in Tools.",style="Info.TLabel",wraplength=750).pack(anchor="w",pady=4)

    def load_recovery(self):
        if self.running or self.preview_running:return
        path=filedialog.askopenfilename(title=self.t("Recovery"),filetypes=[("Recovery job","job.json"),("JSON","*.json")])
        if not path:return
        try:
            source,out,font,opts=read_job(path)
            self.simple_mode.set("advanced");self.change_mode()
            self.select_input(source);self.var["output"].set(out);self.var["font"].set(font)
            for k,v in vars(opts).items():
                if k in self.var:self.var[k].set(v)
            self.scenes=list(opts.scenes);self.refresh_scenes();self.var["recover"].set(True)
            self.recovery_override=Path(path).resolve().parent;self.tabs.select(0);self.log(f"Recovery loaded: {path}")
        except Exception as exc:messagebox.showerror(self.t("Recovery"),str(exc))

    def export_report(self):
        if not self.latest_report:return messagebox.showinfo(self.t("ROM report"),self.t("No completed ROM report yet."))
        path=filedialog.asksaveasfilename(defaultextension=".json",initialfile=Path(self.latest_report["rom"]).stem+".report.json",filetypes=[("JSON","*.json")])
        if not path:return
        try:
            if (self.current_rom and Path(path).resolve()==Path(self.current_rom).resolve()) or Path(path).resolve() in {Path(self.var[k].get()).resolve() for k in ("input","output","font","subtitle_file","menu_background") if self.var[k].get()}:raise ValueError("Choose a separate report file.")
            save_report(path,self.latest_report);self.log(f"Report saved: {path}")
        except Exception as e:messagebox.showerror(self.t("ROM report"),str(e))

    def start_detection(self):
        if self.timeline_running or self.running:return
        try:
            src=Path(self.var["input"].get())
            if not src.is_file():raise ValueError("Choose a video first.")
            opts=self.options()
        except ValueError as exc:messagebox.showerror(self.t("Scene"),str(exc));return
        self.timeline_running=True;self.detect_btn.configure(state="disabled")
        def work():
            try:self.events.put(("detected",detect_scenes(src,opts)))
            except Exception as exc:self.events.put(("detection_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def toggle_pause(self):
        if not self.pause_event:return
        if self.pause_event.is_set():
            self.pause_event.clear();self.pause_btn.configure(text=self.t("Pause"));self.stage.configure(text=self.t("Preparing…"))
        else:
            self.pause_event.set();self.pause_btn.configure(text=self.t("Resume"));self.stage.configure(text=self.t("Paused"))

    def build_main(self,tab):
        outer=ttk.PanedWindow(tab,orient="horizontal");outer.pack(fill="both",expand=True)
        left=ttk.Frame(outer,padding=(0,0,8,0));right=ttk.Frame(outer)
        outer.add(left,weight=1);outer.add(right,weight=1)
        opts=ttk.LabelFrame(left,text="Conversion settings",padding=8);opts.pack(fill="x")
        row=ttk.Frame(opts);row.pack(fill="x",pady=3)
        ttk.Label(row,text="Workers",width=12).pack(side="left")
        self.worker_combo=ttk.Combobox(row,textvariable=self.var["workers"],values=["auto"]+[str(i) for i in range(1,(getattr(os,"process_cpu_count",os.cpu_count)() or 1)+1)],state="readonly",width=9)
        self.worker_combo.pack(side="left")
        ttk.Button(row,text="Detect",command=self.refresh_memory).pack(side="right")
        self.memory_label=ttk.Label(opts,text="",wraplength=320,style="Info.TLabel");self.memory_label.pack(anchor="w",pady=(0,5))
        row=ttk.Frame(opts);row.pack(fill="x",pady=3)
        ttk.Label(row,text="Aspect ratio",width=12).pack(side="left")
        ttk.Combobox(row,textvariable=self.var["aspect"],values=["stretch","fit","crop"],state="readonly",width=11).pack(side="left")
        ttk.Checkbutton(opts,text="Include audio when available",variable=self.var["audio"]).pack(anchor="w",pady=3)
        ttk.Checkbutton(opts,text="Compact ROM (experimental)",variable=self.var["compact"]).pack(anchor="w",pady=3)
        ttk.Label(opts,text="Full: 32 MiB • Compact: smallest power-of-two bank count",wraplength=325,style="Info.TLabel").pack(anchor="w")
        prev=ttk.LabelFrame(right,text="Frame preview",padding=8);prev.pack(fill="both",expand=True)
        self.preview_label=tk.Label(prev,bg="#101318",fg="#c9d4dd",text="No preview yet",width=32,height=10,anchor="center")
        self.preview_label.pack(fill="both",expand=True)
        controls=ttk.Frame(prev);controls.pack(fill="x",pady=(8,0))
        ttk.Label(controls,text="Time (s)").pack(side="left")
        ttk.Entry(controls,textvariable=self.var["preview_time"],width=7).pack(side="left",padx=4)
        view=ttk.Combobox(controls,textvariable=self.var["preview_mode"],values=["NES","Original","Compare"],state="readonly",width=9)
        view.pack(side="left");view.bind("<<ComboboxSelected>>",lambda _:self.show_preview())
        self.preview_btn=ttk.Button(controls,text="Preview",command=self.start_preview);self.preview_btn.pack(side="right")
        self.clip_btn=ttk.Button(left,text="Export 3-second A/V preview…",command=self.start_clip);self.clip_btn.pack(fill="x",pady=(5,0))


    def build_quality(self,tab):
        tab.columnconfigure(0,weight=1);tab.columnconfigure(1,weight=1)
        left=ttk.LabelFrame(tab,text="Picture",padding=10);left.grid(row=0,column=0,sticky="nsew",padx=(0,8))
        row=ttk.Frame(left);row.pack(fill="x",pady=3)
        ttk.Label(row,text="Playback profile").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["profile"],values=list(PROFILES),state="readonly",width=11).pack(side="right")
        self.profile_info=ttk.Label(left,style="Info.TLabel",wraplength=365);self.profile_info.pack(anchor="w")
        row=ttk.Frame(left);row.pack(fill="x",pady=4)
        ttk.Label(row,text="Video palette").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["video_palette"],values=["auto","mono","warm","cool"],state="readonly",width=10).pack(side="right")
        row=ttk.Frame(left);row.pack(fill="x",pady=3)
        ttk.Label(row,text="Color search").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["quality"],values=["fast","balanced","enhanced"],state="readonly",width=11).pack(side="right")
        row=ttk.Frame(left);row.pack(fill="x",pady=2)
        ttk.Label(row,text="Storage").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["compression"],values=["packed","smart","delta","delta-plus","legacy"],state="readonly",width=9).pack(side="right")
        ttk.Checkbutton(left,text="Reuse identical encoded data",variable=self.var["deduplicate"]).pack(anchor="w",pady=2)
        right=ttk.LabelFrame(tab,text="Sound and playback",padding=10);right.grid(row=0,column=1,sticky="nsew")
        row=ttk.Frame(right);row.pack(fill="x",pady=3)
        ttk.Label(row,text="Audio filter").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["audio_filter"],values=["standard","voice","wide"],state="readonly",width=10).pack(side="right")
        ttk.Label(right,text="DMC audio quality").pack(anchor="w")
        ttk.Combobox(right,textvariable=self.var["audio_quality"],values=list(DMC_PROFILES),state="readonly").pack(fill="x",pady=(2,4))
        row=ttk.Frame(right);row.pack(fill="x",pady=2)
        ttk.Label(row,text="TV region").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["region"],values=["ntsc","pal"],state="readonly",width=9).pack(side="right")
        ttk.Label(right,text="PAL: Classic/Wide only · Turbo: NTSC/Packed",wraplength=330,style="Info.TLabel").pack(anchor="w")
        ttk.Checkbutton(right,text="Enable in-video controls",variable=self.var["playback_controls"]).pack(anchor="w",pady=8)
        ttk.Label(right,text="START: pause/resume\nSELECT: scenes/menu · B: main menu\nA: confirm in menus",justify="left",wraplength=310,style="Info.TLabel").pack(anchor="w")
        preset=ttk.LabelFrame(tab,text="Conversion presets",padding=6);preset.grid(row=2,column=0,columnspan=2,sticky="ew",pady=4)
        ttk.Combobox(preset,textvariable=self.var["preset"],values=PRESETS,state="readonly",width=12).pack(side="left")
        ttk.Button(preset,text="Apply preset",command=self.use_preset).pack(side="left",padx=5)
        ttk.Button(preset,text="Recommend automatically",command=self.auto_preset).pack(side="left",padx=5)
        ttk.Button(preset,text="Compare presets…",command=self.compare_presets).pack(side="left",padx=5)
        trim=ttk.LabelFrame(tab,text="Trim source (optional)",padding=4);trim.grid(row=1,column=0,columnspan=2,sticky="ew",pady=4)
        ttk.Label(trim,text="Start").pack(side="left")
        ttk.Entry(trim,textvariable=self.var["trim_start"],width=12).pack(side="left",padx=6)
        ttk.Label(trim,text="End").pack(side="left")
        ttk.Entry(trim,textvariable=self.var["trim_end"],width=12).pack(side="left",padx=6)
        ttk.Label(trim,text="Seconds or MM:SS · blank end = full video",style="Info.TLabel").pack(side="left")
        def refresh(*_):
            opts=Options(profile=self.var["profile"].get(),audio_quality=self.var["audio_quality"].get(),audio=self.var["audio"].get(),region=self.var["region"].get(),compression=self.var["compression"].get())
            pr=get_profile(opts)
            self.profile_info.configure(text=f"{pr.width}×{pr.height} · {pr.fps} FPS · {pr.tiles} tiles/frame\nLogical limit {fmt_time(max_duration(opts))}; ROM capacity varies")
        for key in ("profile","audio_quality","audio","region","compression"):self.var[key].trace_add("write",refresh)
        refresh()

    def build_adjust(self,tab):
        tab.columnconfigure(0,weight=1);tab.columnconfigure(1,weight=1)
        left=ttk.LabelFrame(tab,text="Picture processing",padding=8);left.grid(row=0,column=0,sticky="nsew",padx=(0,8))
        right=ttk.LabelFrame(tab,text="DMC sound processing",padding=8);right.grid(row=0,column=1,sticky="nsew")
        for parent,label,key,lo,hi,step in (
            (left,"Dither strength (%)","dither",0,100,5),
            (left,"Brightness","brightness",-100,100,5),
            (left,"Contrast","contrast",.25,2,.05),
            (left,"Saturation","saturation",0,2,.05),
            (right,"Gain (dB)","gain_db",-30,12,1)):
            row=ttk.Frame(parent);row.pack(fill="x",pady=3)
            ttk.Label(row,text=label).pack(side="left")
            ttk.Spinbox(row,from_=lo,to=hi,increment=step,textvariable=self.var[key],width=8).pack(side="right")
        ttk.Checkbutton(right,text="Normalize audio before gain",variable=self.var["normalize"]).pack(anchor="w",pady=5)
        ttk.Button(left,text="Reset picture",command=lambda:[self.var[k].set(v) for k,v in (("dither","0"),("brightness","0"),("contrast","1"),("saturation","1"))]).pack(anchor="w",pady=3)
        ttk.Label(right,text="Preview the result in Conversion → Compare or export A/V preview.",wraplength=320,style="Info.TLabel").pack(anchor="w",pady=4)
        menu=ttk.LabelFrame(tab,text="Menu appearance",padding=8);menu.grid(row=1,column=0,columnspan=2,sticky="ew",pady=6)
        self.path_row(menu,0,"Background image","menu_background",lambda:self.browse("menu_background",types=[("Image","*.png *.jpg *.jpeg *.bmp *.gif"),("All files","*.*")]))
        row=ttk.Frame(menu);row.grid(row=1,column=0,columnspan=3,sticky="ew",pady=3)
        ttk.Label(row,text="Menu palette").pack(side="left")
        ttk.Combobox(row,textvariable=self.var["menu_theme"],values=["classic","blue","amber","green"],state="readonly",width=10).pack(side="left",padx=6)
        ttk.Button(row,text="Clear background",command=lambda:self.var["menu_background"].set("")).pack(side="right")
        ttk.Label(menu,text="Image is quantized to four colors and 32 extra tile patterns.",style="Info.TLabel").grid(row=2,column=0,columnspan=3,sticky="w")

    def build_timeline(self,tab):
        box=ttk.LabelFrame(tab,text="Trim-relative timeline",padding=10);box.pack(fill="x")
        self.timeline_label=ttk.Label(box,text="Load video duration to enable the timeline.",style="Info.TLabel")
        self.timeline_label.pack(anchor="w",pady=4)
        self.timeline_scale=ttk.Scale(box,from_=0,to=1,command=self.timeline_changed,state="disabled");self.timeline_scale.pack(fill="x",pady=10)
        self.timeline_position=ttk.Label(box,text="0:00.000");self.timeline_position.pack(anchor="w")
        r=ttk.Frame(box);r.pack(fill="x",pady=6)
        self.timeline_load=ttk.Button(r,text="Analyze video / estimate size",command=self.analyze_timeline);self.timeline_load.pack(side="left")
        ttk.Button(r,text="Preview position",command=self.timeline_preview).pack(side="left",padx=5)
        ttk.Button(r,text="Use as scene time",command=self.timeline_scene).pack(side="left",padx=5)
        self.detect_btn=ttk.Button(r,text="Detect scenes…",command=self.start_detection);self.detect_btn.pack(side="left",padx=5)
        estimate=ttk.LabelFrame(tab,text="ROM estimate",padding=10);estimate.pack(fill="x",pady=10)
        self.estimate_label=ttk.Label(estimate,text="Choose a source and analyze it first.",wraplength=750);self.estimate_label.pack(anchor="w")
        ttk.Label(estimate,text="Packed size depends on the actual encoded image data. The estimate is a range, not a promise.",style="Info.TLabel",wraplength=750).pack(anchor="w",pady=4)

    def analyze_timeline(self):
        if self.timeline_running or self.running:return
        try:
            video=Path(self.var["input"].get())
            if not video.is_file():raise ValueError("Choose a video first.")
            opts=self.options()
        except (ValueError,TypeError) as exc:messagebox.showerror(self.t("Timeline"),str(exc));return
        self.timeline_running=True;self.timeline_load.configure(state="disabled");self.estimate_label.configure(text="Analyzing source…")
        def work():
            try:
                info=probe_video(video);_,length=trim_range(info,opts)
                if length<=0:raise ValueError("Source duration unknown.")
                actual=replace(opts,audio=bool(opts.audio and info["audio"]))
                fps=get_profile(actual).fps;n=max(1,round(length*fps))
                try:
                    lo,hi,groups=estimate_rom(n,actual,actual.audio)
                    size=f"{lo/1024**2:.2f} MiB" if lo==hi else (f"{lo/1024**2:.2f}–{hi/1024**2:.2f} MiB" if hi else f"At least {lo/1024**2:.2f} MiB; may exceed 32 MiB.")
                    msg=f"{size} · about {n} frames · {groups} logical groups"
                except ValueError as exc:msg=str(exc)
                self.events.put(("timeline",(video,length,fps,opts,msg)))
            except Exception as exc:self.events.put(("timeline_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def timeline_changed(self,value):
        t=float(value);self.timeline_position.configure(text=f"{int(t)//60}:{t%60:06.3f}")

    def timeline_time(self):
        if not self.timeline_snapshot:raise ValueError("Analyze video first.")
        video,length,fps,opts=self.timeline_snapshot
        if video!=Path(self.var["input"].get()) or (opts.trim_start,opts.trim_end,opts.profile,opts.region)!=(self.var["trim_start"].get(),self.var["trim_end"].get(),self.var["profile"].get(),self.var["region"].get()):
            raise ValueError("Source or timeline settings changed; analyze again.")
        frame=round(self.timeline_scale.get()*fps);frame=min(frame,max(0,round(length*fps)-1))
        return str(round(frame/fps,4))

    def timeline_preview(self):
        try:self.var["preview_time"].set(self.timeline_time());self.tabs.select(0);self.start_preview()
        except ValueError as exc:messagebox.showerror(self.t("Timeline"),str(exc))

    def timeline_scene(self):
        try:self.var["scene_time"].set(self.timeline_time());self.tabs.select(2)
        except ValueError as exc:messagebox.showerror(self.t("Timeline"),str(exc))

    def save_project_dialog(self):
        try:
            opts=self.options()
            path=filedialog.asksaveasfilename(defaultextension=".nesproj",filetypes=[("NES project","*.nesproj")])
            if path:save_project(path,opts,{k:self.var[k].get() for k in (*PATH_KEYS,"keep_temp")});self.log(f"Project saved: {path}")
        except (ValueError,OSError,TypeError) as exc:messagebox.showerror(self.t("Project"),str(exc))

    def load_project_dialog(self):
        if self.running or self.preview_running:return
        path=filedialog.askopenfilename(filetypes=[("NES project","*.nesproj"),("All files","*.*")])
        if not path:return
        try:
            opts,paths=load_project(path)
            for k,v in vars(opts).items():
                if k in self.var:self.var[k].set(v)
            for k,v in paths.items():self.var[k].set(v)
            self.scenes=list(opts.scenes);self.refresh_scenes();self.preview_images=None;self.timeline_snapshot=None;self.recovery_override=None
            self.preview_label.configure(text="No preview yet",image="",width=32,height=10);self.log(f"Project loaded: {path}")
        except (ValueError,OSError,TypeError) as exc:messagebox.showerror(self.t("Project"),str(exc))

    def set_preview_buttons(self,on):
        for b in (self.preview_btn,self.clip_btn):b.configure(state="normal" if on else "disabled")

    def start_clip(self):
        if self.running or self.preview_running:return
        try:
            video=Path(self.var["input"].get())
            if not video.is_file():raise ValueError("Select a video first.")
            seconds=float(self.var["preview_time"].get());opts=self.options()
        except ValueError as exc:messagebox.showerror(self.t("Preview"),str(exc));return
        path=filedialog.asksaveasfilename(defaultextension=".mp4",filetypes=[("MP4 video","*.mp4")],initialfile="nes-preview.mp4")
        if not path:return
        self.preview_running=True;self.set_preview_buttons(False)
        self.log("Rendering 3-second motion preview…")
        def work():
            try:self.events.put(("clip",preview_clip(video,seconds,path,opts)))
            except Exception as e:self.events.put(("clip_error",str(e)))
        threading.Thread(target=work,daemon=True).start()

    def build_log(self,tab):
        self.log_text=tk.Text(tab,height=9,wrap="word",state="disabled",font=("Consolas",10))
        sb=ttk.Scrollbar(tab,command=self.log_text.yview);self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.log_text.pack(side="left",fill="both",expand=True)

    def build_menus(self,tab):
        tab.columnconfigure(0,weight=0,minsize=260);tab.columnconfigure(1,weight=1);tab.rowconfigure(0,weight=1)
        box=ttk.LabelFrame(tab,text="ROM menus",padding=10);box.grid(row=0,column=0,sticky="nsew",padx=(0,9))
        ttk.Checkbutton(box,text="Show start menu",variable=self.var["start_menu"]).pack(anchor="w",pady=3)
        ttk.Checkbutton(box,text="Show end / replay menu",variable=self.var["end_menu"]).pack(anchor="w",pady=3)
        for label,key in [("Optional title (28 ASCII chars)","title"),("Start button (24 chars)","start_label"),("Replay button (24 chars)","replay_label")]:
            ttk.Label(box,text=label).pack(anchor="w",pady=(7,2))
            ttk.Entry(box,textvariable=self.var[key],width=26).pack(fill="x")
        ttk.Button(box,text="Visual menu editor…",command=self.visual_menu_editor).pack(fill="x",pady=(12,4))
        scenes=ttk.LabelFrame(tab,text="Scene selection (up to 9 scenes)",padding=8);scenes.grid(row=0,column=1,sticky="nsew")
        scenes.columnconfigure(0,weight=1);scenes.rowconfigure(3,weight=1)
        row=ttk.Frame(scenes);row.grid(row=0,column=0,sticky="ew")
        ttk.Label(row,text="Time").pack(side="left")
        ttk.Entry(row,textvariable=self.var["scene_time"],width=10).pack(side="left",padx=4)
        ttk.Label(row,text="Name").pack(side="left",padx=(6,0))
        ttk.Entry(row,textvariable=self.var["scene_name"]).pack(side="left",fill="x",expand=True,padx=4)
        buttons=ttk.Frame(scenes);buttons.grid(row=1,column=0,sticky="ew",pady=(6,2))
        self.add_scene_btn=ttk.Button(buttons,text="Add",command=lambda:self.edit_scene(False));self.add_scene_btn.pack(side="left",padx=2)
        ttk.Button(buttons,text="Update",command=lambda:self.edit_scene(True)).pack(side="left",padx=2)
        ttk.Button(buttons,text="Remove",command=self.remove_scene).pack(side="left",padx=2)
        ttk.Label(scenes,text="Time relative to trimmed start • 0:00, 1:30 or 42.5 • Max 27 ASCII chars.",wraplength=460,style="Info.TLabel").grid(row=2,column=0,sticky="w",pady=3)
        tree_area=ttk.Frame(scenes);tree_area.grid(row=3,column=0,sticky="nsew")
        self.scene_tree=ttk.Treeview(tree_area,columns=("time","name"),show="headings",selectmode="browse",height=4)
        self.scene_tree.heading("time",text="Time");self.scene_tree.column("time",width=100,stretch=False)
        self.scene_tree.heading("name",text="Scene name");self.scene_tree.column("name",width=255)
        scroll=ttk.Scrollbar(tree_area,command=self.scene_tree.yview);self.scene_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y");self.scene_tree.pack(side="left",fill="both",expand=True)
        self.scene_tree.bind("<<TreeviewSelect>>",self.select_scene)
        ttk.Button(scenes,text="Scene thumbnails…",command=self.scene_thumbnails).grid(row=4,column=0,sticky="w",pady=(6,0))

    def build_tools(self,tab):
        box=ttk.LabelFrame(tab,text="Files and testing",padding=6);box.pack(fill="x")
        self.path_row(box,0,"Font (1536 B)","font",lambda:self.browse("font",types=[("Font","*.bin"),("All","*.*")]))
        self.path_row(box,1,"Temp parent folder","temp",lambda:self.browse("temp","dir"))
        self.path_row(box,2,"Mesen executable","mesen",lambda:self.browse("mesen"))
        ttk.Checkbutton(box,text="Keep generated temporary files",variable=self.var["keep_temp"]).grid(row=3,column=0,columnspan=2,sticky="w",pady=8)
        ttk.Button(box,text="Build font from .h…",command=self.make_font).grid(row=4,column=0,columnspan=2,sticky="w")
        row=ttk.Frame(tab);row.pack(fill="x",pady=(8,0))
        for label,fn in (("Detect tools",self.detect_tools),("Verify ROM…",self.verify_dialog),("Save log…",self.save_log),("Check updates…",self.check_updates)):
            ttk.Button(row,text=label,command=fn).pack(side="left",padx=4)
        project=ttk.LabelFrame(tab,text="Projects",padding=5);project.pack(fill="x",pady=(8,0))
        ttk.Button(project,text="Save project…",command=self.save_project_dialog).pack(side="left",padx=4)
        ttk.Button(project,text="Load project…",command=self.load_project_dialog).pack(side="left",padx=4)
        ttk.Button(project,text="Saved profiles…",command=self.profile_manager).pack(side="left",padx=4)
        ttk.Button(project,text="Setup…",command=self.setup_wizard).pack(side="left",padx=4)
        ttk.Button(project,text="About…",command=self.about).pack(side="left",padx=4)
        ttk.Label(tab,text="Temporary files use an isolated folder; the selected parent is never deleted.",justify="left",wraplength=730,style="Info.TLabel").pack(anchor="w",pady=4)
        ttk.Label(tab,text="FFmpeg required; FFprobe recommended. Mapper 268 / COOLBOY (NTSC / experimental PAL).",justify="left",wraplength=730).pack(anchor="w",pady=6)

    def refresh_memory(self):
        total,available=memory_info()
        mem=lambda x:f"{x/1024**3:.1f} GiB" if x is not None else "unknown"
        try: workers=choose_workers("auto")
        except ValueError:workers=1
        self.memory_label.configure(text=f"{mem(total)} RAM • {mem(available)} available\nAuto recommends {workers} worker(s)")

    def scene_id(self):
        ids=self.scene_tree.selection()
        return int(ids[0]) if ids else None

    def refresh_scenes(self):
        self.scene_tree.delete(*self.scene_tree.get_children())
        for i,s in enumerate(self.scenes):
            self.scene_tree.insert("", "end",iid=str(i),values=(s.time,s.name))

    def select_scene(self,_=None):
        i=self.scene_id()
        if i is None:return
        s=self.scenes[i];self.var["scene_time"].set(s.time);self.var["scene_name"].set(s.name)

    def edit_scene(self,update):
        try:
            scene=Scene(self.var["scene_time"].get().strip(),self.var["scene_name"].get().strip())
            text_ok(scene.name,27,"Scene name")
            fps=get_profile(Options(profile=self.var["profile"].get(),region=self.var["region"].get())).fps
            edited=self.scenes.copy()
            i=self.scene_id()
            if update:
                if i is None:raise ValueError("Select a scene to update.")
                edited[i]=scene
            else:edited.append(scene)
            if len(edited)>9:raise ValueError("At most 9 scenes.")
            if len({scene_frame(s.time,fps) for s in edited})!=len(edited):raise ValueError("Two scenes cannot use the same encoded frame.")
            self.scenes=sorted(edited,key=lambda s:scene_frame(s.time,fps));self.refresh_scenes()
            self.var["scene_time"].set("");self.var["scene_name"].set("")
        except ValueError as exc:messagebox.showerror(self.t("Scene"),str(exc))

    def remove_scene(self):
        i=self.scene_id()
        if i is not None:
            self.scenes.pop(i);self.refresh_scenes()
            self.var["scene_time"].set("");self.var["scene_name"].set("")

    def options(self):
        keys=["workers","audio","aspect","start_menu","end_menu","title","start_label","replay_label","compact","profile","audio_quality","quality","deduplicate","playback_controls","trim_start","trim_end","region","compression","dither","brightness","contrast","saturation","gain_db","normalize","menu_background","menu_theme","subtitle_file","backend","loop","sync_audio","menu_title_row","menu_button_row","menu_button_col","menu_gap","menu_scene_row","scene_label","menu_cursor","menu_palette","video_palette","subtitle_color","subtitle_position","subtitle_lines","audio_offset_ms","audio_filter"]
        opts=Options(**{k:self.var[k].get() for k in keys},scenes=list(self.scenes))
        return validate_options(opts)

    def set_preset_options(self,opts):
        for key in ("profile","quality","compression","audio_quality","compact","audio"):
            self.var[key].set(getattr(opts,key))
        self.timeline_snapshot=None

    def use_preset(self):
        if self.running:return
        try:
            opts=apply_preset(self.options(),self.var["preset"].get())
            validate_options(opts);self.set_preset_options(opts)
        except ValueError as exc:messagebox.showerror(self.t("Settings"),str(exc))

    def analyze_source(self,kind):
        if self.running or self.analysis_running:return
        try:
            opts=self.options();source=Path(self.var["input"].get())
            if not source.is_file():raise ValueError("Choose a video first.")
        except ValueError as exc:messagebox.showerror(self.t("Settings"),str(exc));return
        self.analysis_running=True;self.log("Analyzing sample frames…")
        def work():
            try:
                info=probe_video(source);_,length=trim_range(info,opts)
                if length<=0:raise ValueError("Duration unknown.")
                payload=recommend(opts,info,length) if kind=="recommend" else compare(source,opts,info,length)
                self.events.put((kind,payload))
            except Exception as exc:self.events.put(("analysis_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def auto_preset(self):self.analyze_source("recommend")
    def compare_presets(self):self.analyze_source("compare")

    def show_comparison(self,rows):
        w=tk.Toplevel(self);w.configure(bg="#20242b" if self.var["dark"].get() else "#d9d9d9");w.title(self.t("Compare presets…"));w.geometry("850x330")
        ttk.Label(w,text=self.t("Three samples; lower RGB error is better. Size is a conservative range, not a full encode."),wraplength=810).pack(padx=10,pady=10)
        cols=("preset","profile","rmse","ms","bytes","size")
        table=ttk.Treeview(w,columns=cols,show="headings",height=5)
        for k,label,width in zip(cols,("Preset","Profile","RGB RMSE","ms/frame","Sample bytes","ROM range MiB"),(105,100,105,105,135,230)):
            table.heading(k,text=self.t(label));table.column(k,width=width)
        for r in rows:
            if "error" in r:table.insert("","end",values=(r["name"],"—","—","—","—",r["error"]))
            else:
                hi=f"{r['high']/1024**2:.2f}" if r["high"] else "?"
                table.insert("","end",values=(r["name"],r["profile"],r["rmse"],r["ms"],r["payload"],f"{r['low']/1024**2:.2f}–{hi}"))
        table.pack(fill="both",expand=True,padx=10)
        def choose():
            if not table.selection():return
            name=table.item(table.selection()[0],"values")[0];self.var["preset"].set(name);self.use_preset();w.destroy()
        ttk.Button(w,text=self.t("Apply preset"),command=choose).pack(pady=10)

    def visual_menu_editor(self):
        if self.running:return
        w=tk.Toplevel(self);w.title(self.t("Visual menu editor…"));w.geometry("850x620")
        panel=ttk.Frame(w,padding=12);panel.pack(side="left",fill="y")
        right=ttk.Frame(w,padding=8);right.pack(side="right",fill="both",expand=True)
        keys=("menu_title_row","menu_button_row","menu_button_col","menu_gap","menu_scene_row","scene_label","menu_cursor","menu_palette","title","start_label","replay_label","menu_theme")
        draft={k:tk.StringVar(value=self.var[k].get()) for k in keys}
        labels=("Title row","Button row","Button column (0=auto)","Button spacing","Scene start row","Scene selector text","Cursor","Custom NES palette","Title","Start label","Replay label","Menu palette")
        for i,(k,label) in enumerate(zip(keys,labels)):
            ttk.Label(panel,text=self.t(label)).grid(row=i,column=0,sticky="w",pady=3)
            if k=="menu_theme":ttk.Combobox(panel,textvariable=draft[k],values=["classic","blue","amber","green"],width=13,state="readonly").grid(row=i,column=1,sticky="ew")
            else:ttk.Entry(panel,textvariable=draft[k],width=16).grid(row=i,column=1,sticky="ew")
        page=tk.StringVar(value="start");selection=tk.StringVar(value="1")
        header=ttk.Frame(right);header.pack(fill="x")
        ttk.Combobox(header,textvariable=page,values=["start","scenes","end"],state="readonly",width=8).pack(side="left")
        ttk.Label(header,text=self.t("Selection")).pack(side="left",padx=6);ttk.Spinbox(header,textvariable=selection,from_=1,to=9,width=4).pack(side="left")
        image_label=ttk.Label(right);image_label.pack(pady=4)
        status=ttk.Label(right,wraplength=410,style="Info.TLabel");status.pack(fill="x")
        def draft_options():
            # Build from current project, then validate editable fields as a group.
            data={k:self.var[k].get() for k in Options().__dict__ if k in self.var}
            data.update({k:v.get() for k,v in draft.items()})
            return validate_options(Options(**data,scenes=list(self.scenes)))
        def refresh(*_):
            try:
                opts=draft_options()
                rgb=render_menu(opts,Path(self.var["font"].get()).read_bytes(),["start","scenes","end"].index(page.get()),max(0,int(selection.get())-1))
                photo=ImageTk.PhotoImage(Image.fromarray(rgb).resize((384,360),Image.Resampling.NEAREST),master=w)
                image_label.configure(image=photo);image_label.image=photo
                status.configure(text=self.t("Preview uses NES tiles and palette. 32×30 tile grid."))
            except Exception as exc:status.configure(text=str(exc))
        def save():
            try:
                opts=draft_options()
                for k in keys:self.var[k].set(getattr(opts,k))
                self.recovery_override=None;w.destroy()
            except Exception as exc:status.configure(text=str(exc))
        for v in [*draft.values(),page,selection]:v.trace_add("write",refresh)
        ttk.Button(panel,text=self.t("Apply menu"),command=save).grid(row=len(keys),columnspan=2,sticky="ew",pady=12)
        refresh()

    def scene_thumbnails(self):
        if self.running or self.analysis_running:return
        if not self.scenes:messagebox.showinfo(self.t("Scene"),self.t("Add a scene first."));return
        try:
            source=Path(self.var["input"].get());opts=self.options()
            if not source.is_file():raise ValueError("Choose a video first.")
        except ValueError as exc:messagebox.showerror(self.t("Scene"),str(exc));return
        self.analysis_running=True
        def work():
            rows=[]
            for scene in opts.scenes:
                try:_,rgb=preview(source,float(time_seconds(scene.time)),opts);rows.append((scene,rgb))
                except Exception:rows.append((scene,None))
            self.events.put(("thumbnails",rows))
        threading.Thread(target=work,daemon=True).start()

    def show_thumbnails(self,rows):
        w=tk.Toplevel(self);w.configure(bg="#20242b" if self.var["dark"].get() else "#d9d9d9");w.title(self.t("Scene thumbnails…"))
        w.geometry("760x620")
        for i,(scene,rgb) in enumerate(rows):
            card=ttk.LabelFrame(w,text=f"{scene.time} · {scene.name}",padding=5);card.grid(row=i//3,column=i%3,padx=5,pady=5,sticky="nsew")
            if rgb is not None:
                pic=ImageTk.PhotoImage(Image.fromarray(rgb).resize((176,132),Image.Resampling.NEAREST),master=w)
                lab=ttk.Label(card,image=pic);lab.image=pic;lab.pack()
            else:ttk.Label(card,text=self.t("No preview yet")).pack()
            def select(scene=scene):
                if scene in self.scenes:
                    n=self.scenes.index(scene);self.scene_tree.selection_set(str(n));self.select_scene();self.tabs.select(2);w.destroy()
            ttk.Button(card,text=self.t("Edit scene"),command=select).pack(fill="x",pady=3)

    def detect_tools(self):
        from converter import find_tool
        exe=find_program("Mesen",[app_dir(),app_dir()/"Mesen",Path.home()/"Downloads"])
        if exe:self.var["mesen"].set(exe);self.save_config()
        msg="\n".join([f"FFmpeg: {find_tool('ffmpeg',False) or 'not found'}",f"FFprobe: {find_tool('ffprobe',False) or 'not found'}",f"Mesen: {exe or self.var['mesen'].get() or 'not found'}"])
        self.log(msg);messagebox.showinfo(self.t("Detect tools"),msg)

    def verify_dialog(self):
        path=filedialog.askopenfilename(filetypes=[("NES ROM","*.nes")])
        if not path:return
        try:
            result=verify_rom(path);msg=json.dumps(result,indent=2);self.log(msg);messagebox.showinfo(self.t("Verify ROM…"),msg)
        except (OSError,ValueError) as exc:messagebox.showerror(self.t("Verify ROM…"),str(exc))

    def save_log(self):
        path=filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Text","*.txt")])
        if not path:return
        try:
            if Path(path).suffix.lower()!=".txt":raise ValueError("Use a .txt file.")
            if Path(path).resolve() in {Path(self.var[k].get()).resolve() for k in ("input","output","font","subtitle_file","menu_background") if self.var[k].get()}:raise ValueError("Choose a separate log file.")
            Path(path).write_text(self.log_text.get("1.0","end-1c"),encoding="utf-8")
        except (OSError,ValueError) as e:messagebox.showerror(self.t("Save log…"),str(e))

    def check_updates(self):
        def work():
            try:self.events.put(("release",check_release()))
            except Exception as exc:self.events.put(("release_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def make_font(self):
        h=filedialog.askopenfilename(filetypes=[("C header","*.h"),("All","*.*")])
        if not h:return
        p=filedialog.asksaveasfilename(defaultextension=".bin",initialfile="font.bin",filetypes=[("Font","*.bin")])
        if not p:return
        try:generate_font(h,p);self.var["font"].set(p);self.log(f"Generated font: {p}")
        except (ValueError,OSError) as exc:messagebox.showerror(self.t("Font"),str(exc))

    def start_preview(self):
        if self.preview_running or self.running:return
        try:
            video=Path(self.var["input"].get())
            if not video.is_file():raise ValueError("Select a video first.")
            seconds=float(self.var["preview_time"].get())
            opts=self.options()
        except ValueError as exc:messagebox.showerror(self.t("Preview"),str(exc));return
        self.preview_running=True;self.set_preview_buttons(False);self.preview_label.configure(text="Encoding preview…",image="",width=32,height=10)
        def work():
            try:self.events.put(("preview",preview(video,seconds,opts)))
            except Exception as exc:self.events.put(("preview_error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def show_preview(self):
        if self.preview_images is None:return
        mode=self.var["preview_mode"].get()
        rgb=np.concatenate(self.preview_images,axis=1) if mode=="Compare" else self.preview_images[1 if mode=="NES" else 0]
        zoom=2 if mode!="Compare" and self.winfo_height()>=710 and (rgb.shape[0]<=96 or self.winfo_height()>=750) else 1
        scaled=np.repeat(np.repeat(rgb,zoom,axis=0),zoom,axis=1)
        data=f"P6\n{scaled.shape[1]} {scaled.shape[0]}\n255\n".encode()+scaled.tobytes()
        self.preview_photo=tk.PhotoImage(data=data,format="PPM")
        self.preview_label.configure(image=self.preview_photo,text="Original   |   NES" if mode=="Compare" else "",compound="top",width=scaled.shape[1],height=scaled.shape[0]+(20 if mode=="Compare" else 0))

    def save_config(self):
        try:atomic_json(config_path(),{"mesen":self.var["mesen"].get(),"language":self.var["language"].get(),"dark":self.var["dark"].get(),"mode":self.simple_mode.get(),"setup_complete":self.setup_complete})
        except OSError:pass

    def log(self,msg):
        self.log_text.configure(state="normal");self.log_text.insert("end",msg+"\n")
        self.log_text.see("end");self.log_text.configure(state="disabled")

    def start(self):
        if self.running or self.preview_running:return
        try:
            video=Path(self.var["input"].get())
            if not video.is_file():raise ValueError("Choose an input video.")
            if not self.var["output"].get().strip():raise ValueError("Choose an output ROM.")
            output=Path(self.var["output"].get())
            if output.resolve()==video.resolve():raise ValueError("Output and source must be different.")
            self.launch_jobs([(video,output)])
        except (ValueError,OSError) as exc:messagebox.showerror(self.t("Settings"),str(exc))

    def start_batch(self):
        if self.running or self.preview_running:return
        paths=filedialog.askopenfilenames(title="Select videos",filetypes=[("Video","*.mp4 *.webm *.mkv *.avi *.mov *.mpeg *.gif"),("All files","*.*")])
        if not paths:return
        folder=filedialog.askdirectory(title="Choose ROM output folder")
        if not folder:return
        try:
            jobs=plan_batch(paths,folder)
            if not messagebox.askyesno(self.t("Batch"),f"Convert {len(jobs)} videos using the same settings, trim and scene times?"):return
            self.launch_jobs(jobs)
        except (ValueError,OSError) as exc:messagebox.showerror(self.t("Batch"),str(exc))

    def launch_jobs(self,jobs,queue_ids=None):
        if self.running or self.preview_running:return
        if not jobs:return
        if not isinstance(jobs[0],JobSpec):
            opts=self.job_options()
            recovery=self.recovery_override if len(jobs)==1 else None
            jobs=[self.snapshot_job(video,output,opts,recovery) for video,output in jobs]
        validate_queue(jobs)
        for j in jobs:choose_workers(j.options.workers)
        existing={j.output.resolve() for j in jobs if j.output.exists()}
        if existing and not messagebox.askyesno(self.t("Overwrite ROMs"),f"Replace {len(existing)} existing ROM file(s)?"):return
        self.recovery_override=None
        self.save_config();self.cancel_event=threading.Event();self.pause_event=threading.Event();self.running=True
        self.current_rom=None;self.latest_report=None
        self.start_btn.configure(state="disabled");self.batch_btn.configure(state="disabled");self.cancel_btn.configure(state="normal");self.pause_btn.configure(text=self.t("Pause"),state="normal");self.mesen_btn.configure(state="disabled");self.set_preview_buttons(False)
        self.refresh_queue()
        self.bar["value"]=0;self.percent.configure(text="0.0%");self.stage.configure(text="Preparing…");self.details.configure(text="Reading source video.")
        def work():
            begin=time.monotonic();completed=0;last=None
            for i,j in enumerate(jobs):
                qid=queue_ids[i] if queue_ids is not None else None
                if self.cancel_event.is_set():
                    self.events.put(("cancelled",None));return
                self.events.put(("job_status",(qid,"Running")))
                try:
                    def report(d):
                        if len(jobs)>1:
                            d=dict(d);d["percent"]=(i+d["percent"]/100)*100/len(jobs)
                            d["elapsed"]=time.monotonic()-begin;d["stage"]=f"{i+1}/{len(jobs)}: "+d["stage"]
                            d["eta"]=d["elapsed"]*(100-d["percent"])/d["percent"] if d["percent"]>=1 else None
                        self.events.put(("progress",d))
                    self.events.put(("log",f"File {i+1}/{len(jobs)}: {j.source.name}"))
                    checkpoint=j.checkpoint or (default_job(j.source,j.output,j.font,j.options,j.temp) if j.recover else None)
                    result=convert(j.source,j.output,j.font,j.options,j.temp,j.keep,log=lambda msg:self.events.put(("log",msg)),on_progress=report,cancel=self.cancel_event,overwrite=j.output.resolve() in existing,pause=self.pause_event,checkpoint=checkpoint)
                    completed+=1;last=(j.output.resolve(),result)
                    self.events.put(("history",(j,"Completed",result.get("report"),"")))
                    self.events.put(("job_status",(qid,"Completed")))
                    self.events.put(("last_rom",last))
                except Cancelled as exc:
                    self.events.put(("history",(j,"Cancelled",None,str(exc))));self.events.put(("job_status",(qid,"Cancelled")));self.events.put(("cancelled",None));return
                except Exception as exc:
                    self.events.put(("history",(j,"Error",None,str(exc))));self.events.put(("job_status",(qid,"Error")));self.events.put(("error",str(exc)));return
            if last:
                last[1]["batch_count"]=completed;self.events.put(("finished",last))
        threading.Thread(target=work,daemon=True).start()

    def cancel(self):
        if self.cancel_event:
            self.cancel_event.set();self.cancel_btn.configure(state="disabled");self.stage.configure(text="Cancelling…")

    def update_progress(self,d):
        self.bar["value"]=d["percent"];self.percent.configure(text=f"{d['percent']:.1f}%")
        self.stage.configure(text=self.t("Paused") if self.pause_event and self.pause_event.is_set() else self.t(d["stage"]))
        units=""
        if d["stage"].endswith("Encoding video"):units=f"{int(d['done'])}/{int(d['total'])} frames · {d['speed'] or 0:.1f} frames/s · "
        self.details.configure(text=f"{units}Elapsed: {fmt_time(d['elapsed'])}   ·   Estimated remaining: {fmt_time(d['eta'])}")

    def finish(self):
        self.running=False;self.cancel_event=None;self.pause_event=None
        self.start_btn.configure(state="normal");self.batch_btn.configure(state="normal");self.cancel_btn.configure(state="disabled");self.pause_btn.configure(state="disabled",text=self.t("Pause"))
        if not self.preview_running:self.set_preview_buttons(True)
        if self.current_rom:self.mesen_btn.configure(state="normal")
        self.refresh_queue()
        if self.close_after:self.destroy();return

    def process_events(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=="wizard_gpu":
                    label,ready=data
                    if label.winfo_exists():label.configure(text="CUDA: "+self.t("Available (experimental)" if ready else "CPU only / CUDA unavailable"))
                elif kind=="job_status":
                    qid,status=data
                    if qid is not None:self.queue_states[qid]=status;self.refresh_queue()
                elif kind=="history":
                    try:record_history(*data)
                    except (ValueError,OSError) as exc:self.log(f"History save failed: {exc}")
                elif kind=="last_rom":
                    self.current_rom,result=data;self.latest_report=result.get("report")
                elif kind=="log":self.log(data)
                elif kind=="progress":self.update_progress(data)
                elif kind=="timeline":
                    self.timeline_running=False;self.timeline_load.configure(state="normal")
                    video,length,fps,opts,msg=data;self.timeline_snapshot=(video,length,fps,opts)
                    self.timeline_scale.configure(to=max(0,length-1/fps),state="normal");self.timeline_scale.set(0)
                    self.timeline_label.configure(text=f"Trimmed duration {fmt_time(length)} · {fps} FPS · {video.name}")
                    self.estimate_label.configure(text=msg)
                elif kind=="timeline_error":
                    self.timeline_running=False;self.timeline_load.configure(state="normal");self.timeline_snapshot=None
                    self.estimate_label.configure(text=data);self.timeline_scale.configure(state="disabled")
                elif kind=="recommend":
                    self.analysis_running=False;name,opts=data
                    if messagebox.askyesno(self.t("Recommend automatically"),f"Recommended: {name}. Apply these settings?"):
                        self.var["preset"].set(name);self.set_preset_options(opts)
                elif kind=="compare":
                    self.analysis_running=False;self.show_comparison(data)
                elif kind=="thumbnails":
                    self.analysis_running=False;self.show_thumbnails(data)
                elif kind=="analysis_error":
                    self.analysis_running=False;messagebox.showerror(self.t("Settings"),data)
                elif kind=="release":
                    tag,new=data
                    if messagebox.askyesno(self.t("Check updates…"),f"GitHub: {tag} · Local: v{VERSION}\n"+("Newer release. " if new else "No newer release. ")+"Open release page?"):webbrowser.open(RELEASES)
                elif kind=="release_error":
                    if messagebox.askyesno(self.t("Check updates…"),f"Could not check release: {data}\nOpen releases page?"):webbrowser.open(RELEASES)
                elif kind=="detected":
                    self.timeline_running=False;self.detect_btn.configure(state="normal")
                    if messagebox.askyesno(self.t("Scene"),f"Detected {len(data)} scene marker(s). Replace current scene list?"):
                        self.scenes=data;self.refresh_scenes();self.tabs.select(2)
                elif kind=="detection_error":
                    self.timeline_running=False;self.detect_btn.configure(state="normal");messagebox.showerror(self.t("Scene"),data)
                elif kind=="preview":
                    self.preview_running=False;self.preview_images=data
                    self.show_preview()
                    if not self.running:self.set_preview_buttons(True)
                elif kind=="clip":
                    self.preview_running=False;self.set_preview_buttons(True);self.log(f"Preview saved: {data}")
                    messagebox.showinfo(self.t("Preview saved"),str(data))
                elif kind=="clip_error":
                    self.preview_running=False;self.set_preview_buttons(True);messagebox.showerror(self.t("Preview"),data)
                elif kind=="preview_error":
                    self.preview_running=False;self.preview_images=None;self.preview_label.configure(text=data,image="",width=32,height=10)
                    if not self.running:self.set_preview_buttons(True)
                elif kind=="finished":
                    self.current_rom,result=data;self.latest_report=result.get("report")
                    self.mesen_btn.configure(state="normal")
                    self.log(f"Success: {result['frames']} frames, {result['size']/1024**2:.2f} MiB.")
                    self.finish()
                    if self.close_after:return
                    messagebox.showinfo(self.t("Conversion complete"),f"{result.get('batch_count',1)} ROM(s) saved.\nLast output:\n{self.current_rom}")
                elif kind=="cancelled":
                    self.stage.configure(text="Cancelled");self.log("Conversion cancelled. Existing output was preserved.");self.finish()
                    if self.close_after:return
                elif kind=="error":
                    self.stage.configure(text="Error");self.log("ERROR: "+data);self.finish()
                    if self.close_after:return
                    messagebox.showerror(self.t("Conversion error"),data)
        except queue.Empty:pass
        self.after(80,self.process_events)

    def open_mesen(self):
        exe=Path(self.var["mesen"].get())
        if not exe.is_file():
            found=find_program("Mesen",[app_dir(),app_dir()/"Mesen",Path.home()/"Downloads"])
            if found:self.var["mesen"].set(found);exe=Path(found);self.save_config()
            else:self.browse("mesen");exe=Path(self.var["mesen"].get())
        if not exe.is_file() or not self.current_rom or not self.current_rom.is_file():return
        try:subprocess.Popen([str(exe),str(self.current_rom)],creationflags=creationflags())
        except OSError as exc:messagebox.showerror(self.t("Mesen"),str(exc))

    def close(self):
        if self.running:
            if messagebox.askyesno(self.t("Exit"),"Cancel the running conversion and exit?"):
                self.close_after=True;self.cancel()
            return
        self.save_config();self.destroy()

if __name__=="__main__":
    multiprocessing.freeze_support()
    App().mainloop()
