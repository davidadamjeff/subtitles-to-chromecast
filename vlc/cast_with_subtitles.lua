-- Installed by install.sh, which fills in the launcher path below.
-- Hands the video open in VLC to "Cast with subtitles.command", which plays it on a Chromecast with subtitles.
local LAUNCHER = "@LAUNCHER@"
local dialog = nil

function descriptor()
  return {
    title = "Cast with subtitles",
    version = "1.0",
    shortdesc = "Cast with subtitles",
    description = "Play the open video on a Chromecast, with its subtitles, from the current position.",
    capabilities = {}
  }
end

local function quote(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

local function fail(message)
  vlc.msg.err("[cast_with_subtitles] " .. message)
  dialog = vlc.dialog("Cast with subtitles")
  dialog:add_label(message, 1, 1, 1, 1)
  dialog:add_button("OK", close, 1, 2, 1, 1)
  dialog:show()
end

local function exists(path)
  local f = io.open(path, "r")
  if f then f:close() end
  return f ~= nil
end

local function cast()
  local item, input = vlc.input.item(), vlc.object.input()
  if not item or not input then return "Open a video in VLC first." end
  local path = vlc.strings.make_path(item:uri())
  if not path or not exists(path) then return "Only videos stored on this Mac can be cast." end
  local ext = (path:match("%.([^./]+)$") or ""):lower()
  if ext ~= "mp4" and ext ~= "m4v" and ext ~= "mkv" then return "Only .mp4, .m4v and .mkv videos can be cast." end
  if not exists(LAUNCHER) then return "The launcher is missing: " .. LAUNCHER end

  local args = { quote(LAUNCHER), quote(path), "--from-vlc" }
  local seconds = math.floor((vlc.var.get(input, "time") or 0) / 1000000)
  if seconds > 10 then
    args[#args + 1] = "--start"
    args[#args + 1] = string.format("%d", seconds)
  end
  -- The list starts with "Disable" (-1); the rest follows the video's own track order.
  local current, number = vlc.var.get(input, "spu-es"), 0
  for _, id in ipairs((vlc.var.get_list(input, "spu-es")) or {}) do
    if id ~= -1 then
      number = number + 1
      if id == current then
        args[#args + 1] = "--sub-number"
        args[#args + 1] = string.format("%d", number)
      end
    end
  end

  -- Terminal can't be given arguments, so write a small script and open that.
  local folder = os.getenv("HOME") .. "/Library/Caches/subtitles-to-chromecast"
  local script = folder .. "/Cast from VLC.command"
  os.execute("/bin/mkdir -p " .. quote(folder))
  local f, err = io.open(script, "w")
  if not f then return "Could not write " .. script .. ": " .. tostring(err) end
  -- The position is only right the first time, so the script then turns itself into a plain shortcut to the launcher.
  f:write("#!/bin/zsh\n{\n  printf '%s\\n' '#!/bin/zsh' " .. quote("exec " .. quote(LAUNCHER)) .. " > \"$0\"\n  exec "
    .. table.concat(args, " ") .. "\n}\n")
  f:close()
  os.execute("/bin/chmod 700 " .. quote(script))
  vlc.playlist.stop()
  os.execute("/usr/bin/open -a Terminal " .. quote(script))
  vlc.msg.info("[cast_with_subtitles] started " .. path)
end

function activate()
  local message = cast()
  if message then fail(message) else vlc.deactivate() end
end

function deactivate()
  if dialog then dialog:delete(); dialog = nil end
end

function close()
  vlc.deactivate()
end
