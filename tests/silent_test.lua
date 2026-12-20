local n=0;local phase=0;local dmc=false
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local f=io.open("./silent-test.txt","w")
local function done(code,msg) f:write(msg.."\n");f:close();emu.stop(code) end
emu.addMemoryCallback(function(a,v) if v&0x10~=0 then dmc=true end end,emu.callbackType.write,0x4015,0x4015)
emu.addEventCallback(function() emu.setInput({start=n>=40 and n<43},0) end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 if r(8)>=128 then phase=1 end
 if phase==1 and r(8)<128 and r(11)==2 then
  if dmc then done(1,"unexpected DMC activation")
  elseif r(3)~=18 then done(2,"wrong final frame: "..r(3))
  else done(0,"PASS 512 KiB mapper 268 silent video through last frame; DMC remains disabled") end
 end
 if n>200 then done(3,"timeout") end
end,emu.eventType.endFrame)
