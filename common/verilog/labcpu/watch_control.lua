local api, uv = vim.api, vim.uv
local dir = vim.env.LABCPU_SESSION
vim.opt.backupdir = {dir .. "//"}
local buf, win = api.nvim_get_current_buf(), api.nvim_get_current_win()
local ns = api.nvim_create_namespace("labcpu.state")

local function cursor()
    local path = dir .. "/cu.cursor"
    assert(vim.fn.writefile({("%d %d"):format(vim.fn.line("."), vim.fn.charcol("."))}, path .. ".new") == 0)
    assert(uv.fs_rename(path .. ".new", path))
end

local function refresh()
    if not api.nvim_buf_is_loaded(buf) or not api.nvim_win_is_valid(win) then return end
    local name, line
    local file = io.open(dir .. "/cu.state")
    if file then
        name, line = file:read("*l"), tonumber(file:read("*l"))
        file:close()
    end
    vim.wo[win].winbar = " %t | " .. (name or "waiting for simulator")
    api.nvim_buf_clear_namespace(buf, ns, 0, -1)
    if line and line > 0 and line <= api.nvim_buf_line_count(buf) then
        api.nvim_buf_set_extmark(buf, ns, line - 1, 0, {
            sign_text = "▶", sign_hl_group = "Search", line_hl_group = "Visual",
        })
    end
end

api.nvim_create_autocmd({"CursorMoved", "CursorMovedI", "BufEnter"}, {buffer = buf, callback = cursor})
local function send_key(key)
    local result = vim.system({"tmux", "send-keys", "-t", vim.env.LABCPU_PANE, key}):wait()
    if result.code ~= 0 then vim.notify(result.stderr, vim.log.levels.ERROR) end
end

local function restart()
    vim.cmd.update()
    cursor()
    assert(vim.fn.writefile({}, dir .. "/restart.request") == 0)
    -- Enter wakes either the TUI or the build-error retry prompt.
    send_key("Enter")
end

for _, key in ipairs({"<F1>", "<Space>r"}) do
    vim.keymap.set("n", key, restart, {buffer = buf, desc = "Restart from FETCH at the cursor state"})
end
for _, binding in ipairs({
    {"<F5>", "n", "Next instruction"}, {"<S-F5>", "p", "Previous instruction"},
    {"<F9>", "]", "Next state"}, {"<S-F9>", "[", "Previous state"},
}) do
    vim.keymap.set("n", binding[1], function() send_key(binding[2]) end, {buffer = buf, desc = binding[3]})
end
-- Some terminal descriptions name shifted F5/F9 as F17/F21.
vim.keymap.set("n", "<F17>", "<S-F5>", {buffer = buf, remap = true})
vim.keymap.set("n", "<F21>", "<S-F9>", {buffer = buf, remap = true})

local watch = assert(uv.new_fs_event())
assert(watch:start(dir, {}, vim.schedule_wrap(function(err, name)
    if err then return vim.notify(err, vim.log.levels.ERROR) end
    if not name or name == "cu.state" then refresh() end
end)))
api.nvim_create_autocmd("VimLeavePre", {once = true, callback = function()
    watch:close()
    uv.fs_unlink(dir .. "/cu.cursor")
end})
cursor()
refresh()
