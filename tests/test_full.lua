local n=0
local groupcounts={144,144,144,144,120,144,144,144,120,144,144,144,144,144,96,144,144,144,144,144,144,144,144,144,144,24,144,144,144,144,144,144,144,144,108,144,144,144,144,144,144,120,144,144,144,144,60,144,144,144,144,144,120,144,144,144,144,144,144,77}
local ready=false
local prevgroup=-1
local prevframe=0
local seenframes=0
local seenlast=false
local path="./"
local f=io.open(path.."full_result.txt","w")
local r=function(a) return emu.read(a,emu.memType.nesMemory) end
local finish=function(code,why) f:write(why.."\n");f:close();emu.stop(code) end
emu.addEventCallback(function()
 emu.setInput({start=n>=40 and n<43},0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
 n=n+1
 local group,frame,active=r(4),r(3),r(8)>=128
 if active then
  ready=true
  if group~=prevgroup then
   if group~=prevgroup+1 then finish(1,"group discontinuity: "..group);return end
   if prevgroup>=0 then
    local count=groupcounts[prevgroup+1]
    -- The CPU may switch groups before the endFrame callback can observe the final
    -- increment. The preceding frame count and group transition account for it.
    if prevframe==count-1 then seenframes=seenframes+1
    elseif prevframe~=count then finish(1,"Invalid prior group frame count "..prevframe);return end
   end
   f:write("Group "..group.." at NES frame "..n.."\n");f:flush()
   prevgroup=group;prevframe=0
  end
  if frame~=prevframe then
   if frame~=prevframe+1 then finish(1,"frame discontinuity: "..frame.." previous "..prevframe);return end
   prevframe=frame;seenframes=seenframes+1
  end
  if group==59 and frame==77 then seenlast=true end
 elseif ready and r(11)==2 then
  if not seenlast or seenframes~=8189 then finish(1,"Count "..seenframes.." (last "..tostring(seenlast)..")");return end
  finish(0,"PASS: continuous playback all "..seenframes.." encoded frames, final menu active at NES frame "..n)
 end
 if n>41500 then finish(2,"Timeout "..n.." group "..group.." frame "..frame) end
end,emu.eventType.endFrame)
