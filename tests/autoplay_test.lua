local n=0;local seen=false;local f=io.open("./autoplay-test.txt","w")
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
emu.addEventCallback(function()
 n=n+1
 if r(8)>=128 then seen=true end
 if seen and r(8)==0 then
  if r(3)==36 then
   f:write("PASS classic 32 MiB ROM auto-start, complete 36 frames, stop without end menu\n");f:close();emu.stop(0)
  else f:write("Wrong end "..r(3));f:close();emu.stop(1) end
 end
 if n>250 then f:write("Timeout");f:close();emu.stop(2) end
end,emu.eventType.endFrame)
