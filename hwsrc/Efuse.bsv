package Efuse;

import Vector::*;
import ConfigReg::*;
import RegIf::*;
import EfuseRegs::*;

typedef struct {
  Bool ecc;
} EfuseCfg;

interface EfuseIfc#(numeric type aw, numeric type dw, numeric type words);
  interface RegIf#(aw, dw) regs;
endinterface

function Bit#(4) nibbleParity(Bit#(32) v);
  return { ^v[31:24], ^v[23:16], ^v[15:8], ^v[7:0] };
endfunction

module mkEfuse#(EfuseCfg cfg)(EfuseIfc#(aw, dw, words))
    provisos (Mul#(TDiv#(dw, 8), 8, dw), Add#(_a, 8, aw),
              Add#(_w0, 8, dw), Add#(_w1, 32, dw),
              Add#(_idx, TLog#(words), 32));

  EfuseRegsIfc#(aw, dw) r <- mkEfuseRegs(EfuseRegsCfg { ecc: cfg.ecc });

  Integer nWords = valueOf(words);
  Vector#(words, Reg#(Bit#(32))) fuse <- replicateM(mkConfigReg(0));
  Reg#(Bit#(32)) lockR  <- mkConfigReg(0);
  Reg#(Bit#(32)) stsR   <- mkConfigReg(0);
  Reg#(Bit#(32)) rdataR <- mkConfigReg(0);

  Reg#(Bool)     cmdPend[2] <- mkCReg(2, False);
  Reg#(Bit#(8))  cmdOp[2]   <- mkCReg(2, 0);

  Bit#(32) addr32 = zeroExtend(r.addr);
  Bit#(TLog#(words)) curIdx = truncate(addr32);
  Bool addrValid = (addr32 < fromInteger(nWords));
  Bit#(4) eccLive = (cfg.ecc && addrValid) ? nibbleParity(fuse[curIdx]) : 4'b0;

  (* no_implicit_conditions, fire_when_enabled *)
  rule drive_regs;
    Bit#(16) nw16 = fromInteger(nWords);
    r.arch_id_in(32'h0600_005A);
    r.cap_in({ 15'b0, pack(cfg.ecc), nw16 });
    r.version_in(32'h0001_0000);
    r.sts_in(stsR);
    r.rdata_in(rdataR);
    r.lock_mask_in(lockR);
    r.ecc_val_in({ 28'b0, eccLive });
  endrule

  rule step_otp (cmdPend[0]);
    cmdPend[0] <= False;
    Bit#(8) op = cmdOp[0];
    Bit#(5) lBit = truncate(r.addr);
    Bit#(32) lMask = (32'h1 << lBit);
    Bool isLocked = ((lockR & lMask) != 0);

    if (!addrValid) begin
      stsR <= 32'h0000_0005; // DONE | RANGE_ERR
    end else if (op[0] == 1'b1) begin
      // Monotone OR-only burn blocked when locked
      if (isLocked) begin
        stsR <= 32'h0000_0003; // DONE | LOCKED_ERR
      end else begin
        Bit#(32) nextVal = fuse[curIdx] | r.wdata;
        fuse[curIdx] <= nextVal;
        rdataR       <= nextVal;
        stsR         <= 32'h0000_0001;
      end
    end else if (op[1] == 1'b1) begin
      // Irreversible sticky lock (0 -> 1 only)
      lockR <= lockR | lMask;
      stsR  <= 32'h0000_0001;
    end else if (op[2] == 1'b1) begin
      rdataR <= fuse[curIdx];
      stsR   <= 32'h0000_0001;
    end
  endrule

  rule catch_sw;
    if (r.cmd_wr) begin
      cmdPend[1] <= True;
      cmdOp[1]   <= truncate(r.cmd_wr_val);
    end
  endrule

  interface regs = r.regs;
endmodule

endpackage
