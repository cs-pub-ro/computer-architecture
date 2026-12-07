module control_unit #(
    parameter p_data_width = 16,
    parameter p_opcode_width = 4,
    parameter p_opcode_ADC = 4'd0,
    parameter p_opcode_SBB1 = 4'd1,
    parameter p_opcode_SBB2 = 4'd2,
    parameter p_opcode_NOT = 4'd3,
    parameter p_opcode_AND = 4'd4,
    parameter p_opcode_OR = 4'd5,
    parameter p_opcode_XOR = 4'd6,
    parameter p_opcode_SHL = 4'd7,
    parameter p_opcode_SHR = 4'd8,
    parameter p_opcode_SAR = 4'd9,
    parameter p_regs_address_width = 3,
    parameter p_RA_address = 3'd0,
    parameter p_RB_address = 3'd1,
    parameter p_RC_address = 3'd2,
    parameter p_SP_address = 3'd3,
    parameter p_XA_address = 3'd4,
    parameter p_XB_address = 3'd5,
    parameter p_BA_address = 3'd6,
    parameter p_BB_address = 3'd7
) (
    `ifdef DEBUG
    output wire [(p_data_width - 1) : 0]       o_w_state_disp_out,
    `endif
    output reg                                 o_r_alu_oe,
    output reg                                 o_r_alu_carry,
    output reg [(p_opcode_width-1) : 0]        o_r_alu_opcode,
    output reg                                 o_r_ram_oe,
    output reg                                 o_r_ram_we,
    output reg                                 o_r_io_oe,
    output reg                                 o_r_io_we,
    output reg [(p_regs_address_width-1) : 0]  o_r_regs_addr,
    output reg                                 o_r_regs_oe,
    output reg                                 o_r_regs_we,
    output reg                                 o_r_pc_oe,
    output reg                                 o_r_pc_we,
    output reg                                 o_r_flags_sel,        // controls FR register input (0 = bus, 1 = alu flags)
    output reg                                 o_r_flags_oe,
    output reg                                 o_r_flags_we,
    output reg                                 o_r_ma_oe,
    output reg                                 o_r_ma_we,
    output reg                                 o_r_ioa_oe,
    output reg                                 o_r_ioa_we,
    output reg                                 o_r_t1_oe,
    output reg                                 o_r_t1_we,
    output reg                                 o_r_t2_oe,
    output reg                                 o_r_t2_we,
    output reg                                 o_r_ir_oe,          // controls IR register output which generates the offset for Jcond instructions
    output reg                                 o_r_ir_we,
    input wire                                 i_w_clk,
    input wire                                 i_w_reset,
    input wire [(p_data_width - 1) : 0]        i_w_ir,
    input wire [(p_data_width - 1) : 0]        i_w_flags
);

localparam l_p_state_width = 16;


wire [0:6]                      l_w_cop;
wire                            l_w_d;
wire [0:1]                      l_w_mod;
wire [0:2]                      l_w_rg;
wire [0:2]                      l_w_rm;

// l_p_state_DECODE instruction
// oeration code
assign l_w_cop  = {i_w_ir[0], i_w_ir[1], i_w_ir[2], i_w_ir[3], i_w_ir[4], i_w_ir[5], i_w_ir[6]};
// direction bit
assign l_w_d    = {i_w_ir[7]};
// addressing mode
assign l_w_mod  = {i_w_ir[8], i_w_ir[9]};
// register
assign l_w_rg   = {i_w_ir[10], i_w_ir[11], i_w_ir[12]};
// register/memory
assign l_w_rm   = {i_w_ir[13], i_w_ir[14], i_w_ir[15]};


// TODO add needed states. For interactive debugging, l_p_state_<STATE> name
// format is required
localparam l_p_state_RESET            = 16'h00;            // initial state
localparam l_p_state_FETCH            = 16'h10;            // load instruction to instruction register
localparam l_p_state_DECODE           = 16'h20;            // analyze loaded instruction
localparam l_p_state_INC_PC           = 16'h90;            // increment program counter

reg [(l_p_state_width - 1) : 0] l_r_state = l_p_state_RESET, l_r_state_next;
reg [(l_p_state_width - 1) : 0] l_r_decoded_src, l_r_decoded_src_next;      // stores decoded source operand load state
reg [(l_p_state_width - 1) : 0] l_r_decoded_dst, l_r_decoded_dst_next;      // stores decoded destination operand load state
reg [(l_p_state_width - 1) : 0] l_r_decoded_exec, l_r_decoded_exec_next;    // stores decoded execute state
reg [(l_p_state_width - 1) : 0] l_r_decoded_store, l_r_decoded_store_next;  // stores decoded store state
reg l_r_decoded_d, l_r_decoded_d_next;                              // stores decoded direction bit
reg [0:2] l_r_decoded_rg, l_r_decoded_rg_next;                      // stores decoded REG operand
`ifdef RESET_FILE
reg [(p_data_width - 1):0] l_r_rst_data [0:15];
initial begin
    $readmemh(`RESET_FILE, l_r_rst_data);
end
`endif
// FSM - sequential part 
always @(posedge i_w_clk or negedge i_w_reset) begin
    if (!i_w_reset) begin
        `ifdef RESET_FILE
        l_r_state <= l_r_rst_data[15];
        `else
        l_r_state <= l_p_state_RESET;
        `endif
    end else begin
        l_r_state <= l_r_state_next;
        if(l_r_state == l_p_state_DECODE) begin
            l_r_decoded_src <= l_r_decoded_src_next;
            l_r_decoded_dst <= l_r_decoded_dst_next;
            l_r_decoded_exec <= l_r_decoded_exec_next;
            l_r_decoded_store <= l_r_decoded_store_next;
            l_r_decoded_d <= l_r_decoded_d_next;
            l_r_decoded_rg <= l_r_decoded_rg_next;
        end
    end
end

// FSM - combinational part
always @(*) begin
    // To not have to write this every time
    l_r_state_next = l_r_state + 'd1;
    l_r_decoded_src_next = l_p_state_RESET;
    l_r_decoded_dst_next = l_p_state_RESET;
    l_r_decoded_exec_next = l_p_state_RESET;
    l_r_decoded_store_next = l_p_state_RESET;
    l_r_decoded_d_next = 0;
    l_r_decoded_rg_next = 0;
    o_r_alu_oe = 0;
    o_r_alu_carry = 0;
    o_r_alu_opcode = 0;
    o_r_ram_oe = 0;
    o_r_ram_we = 0;
    o_r_io_oe = 0;
    o_r_io_we = 0;
    o_r_regs_addr = 0;
    o_r_regs_oe = 0;
    o_r_regs_we = 0;
    o_r_pc_oe = 0;
    o_r_pc_we = 0;
    o_r_flags_sel = 0;
    o_r_flags_oe = 0;
    o_r_flags_we = 0;
    o_r_ma_oe = 0;
    o_r_ma_we = 0;
    o_r_ioa_oe = 0;
    o_r_ioa_we = 0;
    o_r_t1_oe = 0;
    o_r_t1_we = 0;
    o_r_t2_oe = 0;
    o_r_t2_we = 0;
    o_r_ir_oe = 0;
    o_r_ir_we = 0;

    case(l_r_state)
        l_p_state_RESET: begin
            l_r_state_next = l_p_state_RESET;
        end
        default: l_r_state_next = l_p_state_RESET;
    endcase
end

assign o_w_state_disp_out = l_r_state;

endmodule

