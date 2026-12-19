-- Start at the final scene; verify real final-frame transition, both menu options,
-- Back from scene selection, then restart the complete video.
local n=0
local path="./"
local f=io.open(path.."result.txt","w")
local read=function(a) return emu.read(a,emu.memType.nesMemory) end
local phase=0
local nextpress=0
local endframe=nil
local checkedlast=false
local action={}
local snapshot=function(name)
 local o=io.open(path..name..".png","wb");o:write(emu.takeScreenshot());o:close()
end
local finish=function(code,why) f:write(why.."\n");f:close();emu.stop(code) end
emu.addEventCallback(function()
 local p={}
 if phase==0 then
  if n>=40 and n<43 then p.down=true end
  if n>=50 and n<53 then p.a=true end
  if n>=70 and n<72 then p.up=true end
  if n>=82 and n<85 then p.a=true end
 else
  if n>=nextpress and n<nextpress+2 then p=action end
 end
 emu.setInput(p,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 local page,sel,grp,fr,active=read(11),read(12),read(4),read(3),read(8)>=128
 if phase==0 and active then
  if grp~=53 then finish(1,"Incorrect initial group: "..grp);return end
  f:write("Finale Chorus launched, group "..grp.." frame "..fr.."\n");phase=1
 elseif phase==1 then
  if active and grp==59 and fr==77 then checkedlast=true end
  if not active and page==2 and n>200 then
   if not checkedlast then finish(1,"last frame not seen");return end
   endframe=n;phase=2;f:write("Final frame 8189 reached, final menu page active at "..n.."\n")
   nextpress=n+20;action={down=true}
  end
 elseif phase==2 then
  if n==endframe+15 then snapshot("menu_final") end
  if sel==1 and n>=nextpress+2 then nextpress=n+5;action={a=true};phase=3 end
 elseif phase==3 and page==1 then
  f:write("Final SCENE SELECTION opens the scene list\n");phase=4;nextpress=n+20;action={b=true}
 elseif phase==4 then
  if n==nextpress-5 then snapshot("menu_scenes_after_end") end
  if page==2 then
   f:write("B returns to final menu\n");phase=5;nextpress=n+15;action={up=true}
  end
 elseif phase==5 and sel==0 and n>=nextpress+2 then
  phase=6;nextpress=n+5;action={start=true}
 elseif phase==6 and active then
  if grp~=0 or fr>2 then finish(1,"Replay group/frame incorrect");return end
  f:write("Replay launches group "..grp.." frame "..fr.."\n");phase=7;nextpress=n+25;action={}
 elseif phase==7 and n==nextpress then
  if not active or grp~=0 or fr<2 then finish(1,"Playback did not advance");return end
  snapshot("replay_playing");finish(0,"PASS: final menu and replay")
 end
 if n>6000 then finish(2,"Timeout phase "..phase) end
end,emu.eventType.endFrame)
