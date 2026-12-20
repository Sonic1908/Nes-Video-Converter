local n=0
local phase=0
local nextpress=0
local action={}
local path="./"
local f=io.open(path.."av-test.txt","w")
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local dmcaddr,dmclen
local function finish(code,msg) f:write(msg.."\n");f:close();emu.stop(code) end
local function shot(name) local o=io.open(path..name..".png","wb");o:write(emu.takeScreenshot());o:close() end
emu.addMemoryCallback(function(a,v) if a==0x4012 then dmcaddr=v elseif a==0x4013 then dmclen=v end end,emu.callbackType.write,0x4012,0x4013)
emu.addEventCallback(function()
 local buttons={}
 if phase==0 then
  if n>=40 and n<43 then buttons.down=true end
  if n>=50 and n<53 then buttons.a=true end
  if n>=70 and n<73 then buttons.down=true end
  if n>=82 and n<85 then buttons.a=true end
 elseif n>=nextpress and n<nextpress+3 then buttons=action end
 emu.setInput(buttons,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 local page,sel,group,frame,playing=r(11),r(12),r(4),r(3),r(8)>=128
 if phase==0 then
  if n==30 then shot("main_menu") end
  if n==66 then shot("scene_menu"); if page~=1 then finish(1,"Scene page not entered");return end end
  if playing then
   if group~=1 or frame~=1 or dmcaddr~=2 or dmclen~=247 then finish(2,"Seek failed: group="..group.." frame="..frame.." dmc="..tostring(dmcaddr).."/"..tostring(dmclen));return end
   f:write("PASS scene 1 second starts on group 1, exact DMC seek\n");phase=1
  end
 elseif phase==1 and not playing and page==2 then
  f:write("PASS end menu reached\n");phase=2;nextpress=n+15;action={down=true}
 elseif phase==2 then
  if n==nextpress-5 then shot("end_menu") end
  if sel==1 and n>=nextpress+3 then phase=3;nextpress=n+5;action={a=true} end
 elseif phase==3 and page==1 then
  f:write("PASS final scene selector\n");phase=4;nextpress=n+15;action={b=true}
 elseif phase==4 and page==2 then
  phase=5;nextpress=n+15;action={up=true}
 elseif phase==5 and sel==0 and n>=nextpress+3 then
  phase=6;nextpress=n+5;action={a=true}
 elseif phase==6 and playing then
  if group~=0 or frame~=1 then finish(3,"Replay failed");return end
  f:write("PASS replay from group 0\n");phase=7;nextpress=n+15;action={}
 elseif phase==7 and n==nextpress then
  if not playing or frame<2 then finish(4,"Replay stalled");return end
  shot("play");finish(0,"PASS compact ROM playback / navigation")
 end
 if n>450 then finish(5,"Timeout phase "..phase.." page "..page.." group "..group.." frame "..frame) end
end,emu.eventType.endFrame)
