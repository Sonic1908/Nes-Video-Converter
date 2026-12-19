local chapter=CHAPTER
local expected=EXPECTED
local n=0
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local start_addr,start_len
emu.addMemoryCallback(function(a,v)
 if a==0x4012 and start_addr==nil then start_addr=v end
 if a==0x4013 and start_len==nil then start_len=v end
end,emu.callbackType.write,0x4012,0x4013)
emu.addEventCallback(function()
 local p={}
 if chapter<0 then
  if n>=40 and n<43 then p.start=true end
 else
  if n>=40 and n<43 then p.down=true end
  if n>=50 and n<53 then p.a=true end
  if n>=70 and n<70+chapter*6 and (n-70)%6<2 then p.down=true end
  if n>=75+chapter*6 and n<78+chapter*6 then p.a=true end
 end
 emu.setInput(p,0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 if r(8)>=128 then
  local f=io.open("RESULT","w")
  f:write("chapter ",chapter," selected ",r(12)," group ",r(4)," frame ",r(3)," audio address ",tostring(start_addr)," length ",tostring(start_len),"\n");f:close()
  local pass=(r(4)==expected and r(3)<=2 and start_addr==(expected==0 and 0 or 2) and start_len==(expected==0 and 255 or 247))
  emu.stop(pass and 0 or 1)
 elseif n>=200 then emu.stop(2) end
end,emu.eventType.endFrame)
