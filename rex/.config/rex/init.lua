-- Rex config, migrated from tmux (~/.tmux.conf). Prefix: ctrl+b.

-- Let programs that use ctrl+b themselves still receive it.
rex.bind("ctrl+b>ctrl+b", "pane.send_key", { key = "ctrl+b" })

-- Tabs (tmux windows). ctrl+b c opens the tab after the current one, like
-- tmux new-window -a; tab_after is defined at the end of the file.
rex.bind("ctrl+b>c", "tab_after")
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

-- Renames, zoom and balance (tmux , $ t z E)
rex.bind("ctrl+b>,", "client.tab.rename")
rex.bind("ctrl+b>shift+4", "session.rename")
rex.bind("ctrl+b>t", "pane.rename")
rex.bind("ctrl+b>z", "pane.zoom")
rex.bind("ctrl+b>shift+e", "pane.balance")

-- Config
rex.bind("ctrl+b>r", "client.config.reload")

-- Sessions: tmux-style pickers (cmd+k is taken by AeroSpace).
rex.bind("ctrl+b>s", "session.switch")
rex.bind("ctrl+b>w", "pane.go_to")

-- Tabs, windows and sessions
rex.bind("ctrl+b>x", "tab_close_left")
rex.bind("cmd+w", "client.window.close")
rex.bind("cmd+n", "window_existing")
rex.bind("shift+cmd+n", "client.window.new")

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

-- New tab right after the current one, in the current pane's directory.
local RESELECT = [[
rex.sleep(0.2)
rex.client.queue("session.select", { session_id = rex.args.s, window_id = rex.args.w })
]]

rex.action{
  name  = "tab_after",
  title = "New Tab After Current",
  category = "Tab",
  run   = function(ctx)
    local cwd
    if ctx.block_id then
      local r = rex.block.call("com.superlogical.terminal", "pwd", { block_id = ctx.block_id })
      -- pwd is a file://host/path URL; cwd wants a plain path.
      if r and r.pwd then
        cwd = r.pwd:gsub("^file://[^/]*", ""):gsub("%%(%x%x)", function(h)
          return string.char(tonumber(h, 16))
        end)
      end
    end

    local view = rex.session.view{}
    local next_id
    if view then
      for i, w in ipairs(view.windows or {}) do
        if w.window_id == view.active_window_id then
          next_id = view.windows[i + 1] and view.windows[i + 1].window_id
          break
        end
      end
    end

    local w, err = rex.session.new_window{
      layout = rex.layout.block{
        flavor  = "com.superlogical.terminal.shell",
        options = { cwd = cwd },
      },
    }
    if err ~= nil then error(err, 0) end
    if next_id then
      rex.session.move_window{ window_id = w.window_id, before_window_id = next_id }
    end
    -- The app keeps its own tab selection, so show the new tab there too.
    -- Select it by ID: the app may not have seen the move yet.
    rex.client.queue("session.select", { session_id = ctx.session_id, window_id = w.window_id })
    -- The app may get the select before it knows the new tab and ignore it;
    -- send it again shortly after. Run without an app (rex do tab_after),
    -- there is no client to send it to.
    if ctx.client_id then
      rex.exec.start({ REX_BIN, "-C", ctx.client_id, "do", "--args",
        rex.json.encode({ s = ctx.session_id, w = w.window_id }), "-e", RESELECT }, { detach = true })
    end
    return { window_id = w.window_id }
  end,
}

-- Close the current tab and focus the one on its left, like tmux, instead of
-- the one that slides into its place. Closing the first tab focuses the new
-- first tab.
rex.action{
  name  = "tab_close_left",
  title = "Close Tab, Focus Left",
  category = "Tab",
  run   = function(ctx)
    local view = rex.session.view{}
    if not view then return end
    local wins, target = view.windows or {}, nil
    -- Closing the last tab ends the session, like tmux, and closes the app
    -- window instead of leaving it on another session.
    if #wins == 1 then
      rex.call("session.destroy", { session_id = ctx.session_id })
      rex.client.queue("client.window.close")
      return
    end
    for i, w in ipairs(wins) do
      if w.window_id == view.active_window_id then
        target = wins[i - 1] or wins[i + 1]
        break
      end
    end
    if target then
      rex.client.queue("session.select", { session_id = ctx.session_id, window_id = target.window_id })
    end
    -- undoable keeps the app's Undo Close working for about a minute.
    rex.call("session.close_window", { session_id = ctx.session_id, window_id = view.active_window_id, undoable = true })
  end,
}
