local f=io.open("controls-test.txt","w")
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local n=0;local phase=0;local nextpress=40;local action={start=true}
local function done(code,msg) f:write(msg.."\n");f:close();emu.stop(code) end
emu.addEventCallback(function()
 local p={}
 if n>=nextpress and n<nextpress+4 then p=action end
 emu.setInput(p,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1;local playing=r(8)>=128;local page,group,frame=r(11),r(4),r(3)
 if phase==0 and playing and frame>=3 then phase=1;nextpress=n+4;action={select=true}
 elseif phase==1 and not playing and page==1 then f:write("PASS SELECT during video opens scenes\n");phase=2;nextpress=n+12;action={down=true}
 elseif phase==2 and r(12)==1 and n>=nextpress+4 then phase=3;nextpress=n+10;action={a=true}
 elseif phase==3 and playing then
  if group~=1 then done(1,"Wrong seek group "..group);return end
  f:write("PASS A enters second scene\n");phase=4;nextpress=n+10;action={b=true}
 elseif phase==4 and not playing and page==0 then done(0,"PASS B during video returns to main menu") end
 if n>400 then done(1,"Timeout phase="..phase.." group="..group.." frame="..frame.." page="..page) end
end,emu.eventType.endFrame)
