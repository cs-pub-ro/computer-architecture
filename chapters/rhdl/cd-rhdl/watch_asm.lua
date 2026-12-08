local api, uv = vim.api, vim.uv
local dir = vim.env.CD_WATCH_DIR
if vim.env.LABCPU_SESSION then
	vim.opt.backupdir = {dir .. "//"}
end
local source = vim.fs.abspath(vim.fn.argv(0))
local buf = vim.fn.bufnr(source)
local ns = api.nvim_create_namespace("cd.state")
local breakpoints = api.nvim_create_namespace("cd.breakpoints")
local traps = dir .. "/cd.traps"
local preview, present
local active = {}
local mapped = false

local function load_map()
	local map = {}
	local file = io.open(dir .. "/cram.data")
	if file then
		for record in file:lines() do
			local addr, line = record:match("^// \\M([0-9A-F]+)L([1-9]%d*):")
			if addr then
				map[tonumber(addr, 16)] = tonumber(line)
			end
		end
		file:close()
	end
	return map
end

local function assemble_map()
	local result = vim.system({ "didasm", source, "cram.data", "--beautiful-debug" }, { cwd = dir }):wait()
	local map = result.code == 0 and load_map() or {}
	if not next(map) then
		vim.notify("No didasm debug map. " .. (result.stderr or ""), vim.log.levels.ERROR)
	end
	return map
end

local function write_traps()
	local addresses = {}
	for id in pairs(active) do
		table.insert(addresses, ("%04X"):format(id - 1))
	end
	table.sort(addresses)
	-- Publish the complete list in one rename while the simulator is reading.
	local tmp = traps .. "." .. vim.fn.getpid()
	assert(vim.fn.writefile(addresses, tmp) == 0)
	assert(uv.fs_rename(tmp, traps))
end

local function mark_instruction(id, row, enabled)
	local opts = { id = id }
	if enabled then
		opts.sign_text = "●"
		opts.sign_hl_group = "DiagnosticError"
	end
	api.nvim_buf_set_extmark(buf, breakpoints, row, 0, opts)
	active[id] = enabled or nil
end

local function install_map(lines)
	local marked_rows = {}
	for id in pairs(active) do
		local pos = api.nvim_buf_get_extmark_by_id(buf, breakpoints, id, {})
		if pos[1] then
			marked_rows[pos[1]] = true
		end
	end
	api.nvim_buf_clear_namespace(buf, breakpoints, 0, -1)
	active = {}
	local count = api.nvim_buf_line_count(buf)
	for addr, line in pairs(lines) do
		-- Extmark IDs start at one. Their positions follow edits in the buffer.
		if addr <= 0xffff and line <= count then
			mark_instruction(addr + 1, line - 1, marked_rows[line - 1])
		end
	end
	mapped = next(lines) ~= nil
	write_traps()
end

local function toggle_breakpoint()
	if not mapped then
		if vim.bo[buf].modified then
			return vim.notify("Save the assembly file to build its first breakpoint map.")
		end
		install_map(assemble_map())
	end
	local row = api.nvim_win_get_cursor(0)[1] - 1
	local marks = api.nvim_buf_get_extmarks(buf, breakpoints, { row, 0 }, { row, -1 }, {})
	if #marks == 0 then
		return vim.notify("This line has no mapped instruction.")
	end
	local enable = not active[marks[1][1]]
	for _, mark in ipairs(marks) do
		mark_instruction(mark[1], row, enable)
	end
	write_traps()
end

vim.keymap.set("n", "<F9>", toggle_breakpoint, { buffer = buf, desc = "Toggle assembly breakpoint" })

local function show(line)
	api.nvim_buf_clear_namespace(buf, ns, 0, -1)
	if line and line <= api.nvim_buf_line_count(buf) then
		api.nvim_buf_set_extmark(buf, ns, line - 1, 0, {
			sign_text = "▶",
			sign_hl_group = "Search",
			line_hl_group = "Visual",
			priority = 150,
		})
		-- The second view has its own cursor so following the PC preserves edits.
		if not preview or not api.nvim_win_is_valid(preview) then
			preview = api.nvim_open_win(buf, false, { split = "above", height = 6 })
			vim.wo[preview].foldenable = false
			vim.wo[preview].scrollbind = false
			vim.wo[preview].cursorbind = false
			vim.wo[preview].statusline = " cd.state"
		end
		api.nvim_win_set_cursor(preview, { line, 0 })
	end
	vim.cmd.redraw()
end

local function refresh(renamed)
	if not api.nvim_buf_is_loaded(buf) then
		return
	end
	local state = io.open(dir .. "/cd.state")
	if not state then
		if present then
			if preview and api.nvim_win_is_valid(preview) and api.nvim_win_get_buf(preview) == buf then
				-- Keep a usable editor if the user closed the original editing split.
				if api.nvim_win_call(preview, function()
					return vim.fn.winnr("$")
				end) > 1 then
					api.nvim_win_hide(preview)
				end
			end
			preview = nil
			show(nil)
		end
		present = false
		return
	end
	local pc = state:read("*l")
	state:close()
	if renamed or not present then
		present = true
		local lines = load_map()
		if not next(lines) then
			lines = assemble_map()
		end
		install_map(lines)
	end
	local address = pc and pc:match("^(%x%x%x%x)\r?$")
	local pos = address and api.nvim_buf_get_extmark_by_id(buf, breakpoints, tonumber(address, 16) + 1, {})
	show(pos and pos[1] and pos[1] + 1)
end

-- Watch the directory so deleting cd.state doesn't detach the watcher.
local watch = assert(uv.new_fs_event())
assert(watch:start(
	dir,
	{},
	vim.schedule_wrap(function(err, name, events)
		if err then
			return vim.notify(err, vim.log.levels.ERROR)
		end
		if name == "cd.state" or not name then
			refresh(events.rename)
		end
	end)
))
api.nvim_create_autocmd("BufWritePost", {
	buffer = buf,
	callback = function()
		if mapped and not present then
			install_map(assemble_map())
		end
	end,
})
write_traps()
api.nvim_create_autocmd("VimLeavePre", {
	once = true,
	callback = function()
		watch:close()
		uv.fs_unlink(traps)
	end,
})
refresh(false)
