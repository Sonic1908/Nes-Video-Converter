local N=40
local STAGES=5
local RATE=10
local n=0;local phase=0;local startn=nil;local prev=nil;local prevn=nil;local pausestart=nil;local pauseframe=nil;local resumes=0;local writes=0;local bad=0
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local f=io.open("pal-wide-test.txt","w")
local function fail(msg) f:write("FAIL: "..msg.."\n");f:close();emu.stop(1) end
local function finish(msg) f:write(msg.."\n");f:close();emu.stop(0) end
local function shot(path) local o=io.open(path,"wb");o:write(emu.takeScreenshot());o:close() end
emu.addMemoryCallback(function(a,v)
 if a==0x4010 and v&128~=0 and (v&15)~=RATE then bad=bad+1 end
 if a==0x4015 and v&16~=0 then writes=writes+1 end
end,emu.callbackType.write,0x4010,0x4015)
emu.addEventCallback(function()
 local p={}
 if phase==0 and n>=40 and n<43 then p.start=true end
 if phase==1 and startn and n>=startn+35 and n<startn+45 then p.start=true end
 if phase==2 and n>=pausestart+30 and n<pausestart+33 then p.start=true end
 emu.setInput(p,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 local active=r(8)>=128;local frame=r(3);local paused=r(22)==1
 if phase==0 and active then phase=1;startn=n;prev=frame;prevn=n end
 if phase==1 and active then
  if frame~=prev and not paused then
   if frame~=prev+1 or n-prevn~=STAGES then fail("cadence "..frame.." n="..n.." prev="..prev.." interval="..(n-prevn));return end
   prev=frame;prevn=n
  end
  if paused then
   phase=2;pausestart=n;pauseframe=frame;f:write("PASS playback paused on frame "..frame.." at NES frame "..n.."\n")
  end
 end
 if phase==2 then
  if paused and frame~=pauseframe then fail("frame advanced during pause");return end
  if not paused then
   phase=3;resumes=writes;prev=frame;prevn=nil;f:write("PASS pause freeze and resume at frame "..frame.."\n")
  end
 end
 if phase==3 then
  if active and frame~=prev then
   if frame~=prev+1 or (prevn and n-prevn~=STAGES) then fail("resume cadence "..frame);return end
   prev=frame;prevn=n
   if frame==20 then shot("pal-wide-play.png") end
  elseif not active and r(11)==2 then
   if frame~=N or bad>0 or resumes<2 then fail("end frame="..frame.." dmc writes="..resumes.." bad="..bad);return end
   finish("PASS total "..frame.." frames, "..STAGES.." vblanks/frame, DMC rate "..RATE..", resumed DMC, final menu")
  end
 end
 if n>500 then fail("timeout phase "..phase.." frame "..frame) end
end,emu.eventType.endFrame)
