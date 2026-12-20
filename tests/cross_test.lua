local f=io.open("cross-test.txt","w")
local n=0;local phase=0;local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local function done(code,msg) f:write(msg.."\n");f:close();emu.stop(code) end
emu.addEventCallback(function()
 local p={}
 if n>=40 and n<44 then p.down=true end
 if n>=55 and n<59 then p.a=true end
 if n>=75 and n<79 then p.up=true end
 if n>=90 and n<94 then p.a=true end
 emu.setInput(p,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 if phase==0 and r(8)>=128 then
  if r(4)~=16 then done(1,"Scene seek failed: "..r(4));return end
  f:write("PASS direct scene seek to logical group 16 in second physical mapper window\n");phase=1
 elseif phase==1 and r(8)<128 and r(11)==2 then
  if r(3)~=36 then done(2,"Wrong final frame "..r(3));return end
  done(0,"PASS 36 frames of final scene completed")
 end
 if n>400 then done(3,"Timeout "..phase) end
end,emu.eventType.endFrame)
