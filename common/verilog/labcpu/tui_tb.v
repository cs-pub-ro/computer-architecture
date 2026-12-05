// Simulation-only probe. Each byte on stdin advances exactly one rising edge.
module tui_tb;
    reg clk = 0, reset_n = 0;
    cpu dut(.i_w_clk(clk), .i_w_ram_clk(clk), .i_w_reset(reset_n),
            .i_w_regs_disp_addr(4'd0), .i_w_ram_disp_addr(10'd0), .i_w_io_out(16'd0));

    integer i, command;
    reg memory_changed;
    initial begin
        #1 clk = 1;
        #1 clk = 0;
        #1 reset_n = 1;
        memory_changed = 1;
        forever begin
            #1;
            if (memory_changed) begin
                $write("RAM");
                for (i = 0; i < 1024; i = i + 1)
                    $write(" %04h", dut.l_m_ram.block_ram_inst.l_r_data[i]);
                $display("");
            end
            $write("FRAME");
            for (i = 0; i < 8; i = i + 1)
                $write(" %04h", dut.l_m_regfile.l_r_data[i]);
            $write(" %h %h %h %h %h %h %h", dut.l_w_t1_disp_out, dut.l_w_t2_disp_out,
                   dut.l_w_ma_disp_out, dut.l_w_pc_disp_out, dut.l_w_ir_internal,
                   dut.o_w_bus_disp_out, dut.o_w_state_disp_out);
            $write(" %04h %04h %04h", dut.l_w_ioa_disp_out, dut.i_w_io_out, dut.o_w_io_in);
            // The diagram labels flags POSZC. LabCPU stores them as PSZOC.
            $write(" %b %b", {dut.l_w_alu_flags[4], dut.l_w_alu_flags[1],
                              dut.l_w_alu_flags[3:2], dut.l_w_alu_flags[0]},
                             {dut.l_w_flags_internal[4], dut.l_w_flags_internal[1],
                              dut.l_w_flags_internal[3:2], dut.l_w_flags_internal[0]});
            $write(" %h %h %b %h", dut.l_m_alu.l_r_result, dut.l_w_alu_opcode,
                   dut.l_w_alu_carry, dut.l_w_regs_addr);
            $write(" %b", {dut.l_w_t1_we, dut.l_w_t1_oe, dut.l_w_t2_we, dut.l_w_t2_oe,
                           dut.l_w_ma_we, dut.l_w_ram_we, dut.l_w_ma_oe, dut.l_w_regs_oe,
                           dut.l_w_regs_we, dut.l_w_ram_oe, dut.l_w_pc_we, dut.l_w_pc_oe,
                           dut.l_w_ir_we, dut.l_w_ir_oe, dut.l_w_flags_we & dut.l_w_flags_sel,
                           dut.l_w_flags_oe, dut.l_w_flags_we & ~dut.l_w_flags_sel, dut.l_w_alu_oe,
                           dut.l_w_ioa_we, dut.o_w_io_we, dut.o_w_io_oe, dut.l_w_ioa_oe});
            $display(" %b %b %b %b %b", dut.l_m_cu.l_w_cop, dut.l_m_cu.l_w_d,
                     dut.l_m_cu.l_w_mod, dut.l_m_cu.l_w_rg, dut.l_m_cu.l_w_rm);
            $fflush();
            command = $fgetc(32'h8000_0000);
            if (command != 115) $finish;
            memory_changed = dut.l_w_ram_we;
            #1 clk = 1;
            #1 clk = 0;
        end
    end
endmodule
