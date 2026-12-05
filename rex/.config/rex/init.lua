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
rex.bind("cmd+n", "client.window.new")
rex.bind("shift+cmd+n", "session.new")
