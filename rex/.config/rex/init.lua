-- Rex config, migrated from tmux (~/.tmux.conf). Prefix: ctrl+b.

-- Let programs that use ctrl+b themselves still receive it.
rex.bind("ctrl+b>ctrl+b", "pane.send_key", { key = "ctrl+b" })

-- Tabs (tmux windows)
rex.bind("ctrl+b>c", "client.tab.new")
rex.bind("alt+h", "client.tab.previous")
rex.bind("alt+l", "client.tab.next")

-- Splits
rex.bind("ctrl+b>shift+\\", "pane.split", { direction = "right" })
rex.bind("ctrl+b>shift+-", "pane.split", { direction = "down" })

-- Resize
rex.bind("ctrl+b>shift+j", "pane.resize", { amount = 20, direction = "down" })
rex.bind("ctrl+b>shift+k", "pane.resize", { amount = 20, direction = "up" })
rex.bind("ctrl+b>shift+h", "pane.resize", { amount = 20, direction = "left" })
rex.bind("ctrl+b>shift+l", "pane.resize", { amount = 20, direction = "right" })
rex.bind("ctrl+b>alt+j", "pane.resize", { direction = "down" })
rex.bind("ctrl+b>alt+k", "pane.resize", { direction = "up" })
rex.bind("ctrl+b>alt+h", "pane.resize", { direction = "left" })
rex.bind("ctrl+b>alt+l", "pane.resize", { direction = "right" })

-- Pane focus
rex.bind("ctrl+b>h", "pane.focus", { direction = "left" })
rex.bind("ctrl+b>j", "pane.focus", { direction = "down" })
rex.bind("ctrl+b>k", "pane.focus", { direction = "up" })
rex.bind("ctrl+b>l", "pane.focus", { direction = "right" })

-- Config
rex.bind("ctrl+b>r", "client.config.reload")

-- Sessions: tmux-style pickers (cmd+k is taken by AeroSpace).
rex.bind("ctrl+b>s", "session.switch")
rex.bind("ctrl+b>w", "pane.go_to")

-- Tabs, windows and sessions
rex.bind("ctrl+b>x", "client.tab.close")
rex.bind("cmd+w", "client.window.close")
rex.bind("cmd+n", "window_existing")
rex.bind("shift+cmd+n", "session.new")

-- A new window always creates a session in Rex. This action asks for an
-- existing session first, opens the window on it, then closes the empty
-- session the window created. Cancelling the picker creates nothing.
local REX_BIN = (os.getenv("HOME") or "") .. "/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
local CLEANUP = [[
local keep = {}
for _, id in ipairs(rex.args.keep or {}) do keep[id] = true end
local function new_sessions()
  local res = rex.call("session.list", {})
  local found = {}
  for _, s in ipairs(res and res.sessions or {}) do
    if not keep[s.session_id] then found[#found + 1] = s.session_id end
  end
  return found
end
-- Wait up to 5 s for the new window's session, so the window has focus.
local found = {}
for _ = 1, 50 do
  found = new_sessions()
  if #found > 0 then break end
  rex.sleep(0.1)
end
if #found == 0 then return end
rex.client.queue("session.select", { session_id = rex.args.pick })
rex.sleep(0.5)
for _, id in ipairs(found) do
  rex.call("session.attach", { session_id = id })
  rex.call("session.destroy", { session_id = id })
end
]]

local function session_ids()
  local res = rex.call("session.list", {})
  local ids = {}
  for _, s in ipairs(res and res.sessions or {}) do
    ids[s.session_id] = s.label or s.session_id
  end
  return ids
end

rex.action{
  name  = "window_existing",
  title = "New Window on Existing Session",
  category = "Window",
  run   = function(ctx)
    local before = session_ids()
    local items = {}
    for id, label in pairs(before) do
      items[#items + 1] = { id = id, title = label }
    end
    table.sort(items, function(a, b) return a.title < b.title end)

    local pick = rex.ui.pick{ title = "Open session in new window", items = items }
    if not pick then return end

    rex.client.queue("client.window.new")
    -- rex.after doesn't exist in init.lua, so a detached rex script waits
    -- for the window to open, switches it to the pick, and closes the
    -- session the window created.
    local keep = {}
    for id in pairs(before) do keep[#keep + 1] = id end
    rex.exec.start({ REX_BIN, "-C", ctx.client_id, "do", "--args", rex.json.encode({ keep = keep, pick = pick }), "-e", CLEANUP }, { detach = true })
  end,
}
