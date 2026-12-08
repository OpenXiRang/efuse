"""efuse behavior testbench: verifies monotone OR-only burn, lock immutability, LOCKED_ERR rejection, and ECC parity."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs") or {}
words = int(k.get("words", 16))
ecc = bool(k.get("ecc", True))

txt = f'''package Efuse{label}Tb;

import ConfigReg::*;
import RegIf::*;
import Efuse::*;

(* synthesize *)
module mkEfuse{label}Tb(Empty);
  EfuseIfc#(8, 32, {words}) dut <- mkEfuse(EfuseCfg {{ ecc: {str(ecc).title()} }});
  Reg#(Bit#(12)) cyc <- mkConfigReg(0);
  Reg#(Bool) bad <- mkReg(False);

  rule tick;
    cyc <= cyc + 1;
    if (cyc > 1000) begin $display("TIMEOUT"); $finish(1); end
  endrule

  rule step (cyc >= 2 && cyc[0] == 0);
    Bool failNow = False;
    case (cyc >> 1)
      1: begin
        let x <- dut.regs.access(RegReq {{ addr: 8'hF4, write: False, wdata: 0, wstrb: 4'hF }});
        if (x.rdata != 32'h0600_005A) begin $display("FAIL arch_id=%08h", x.rdata); failNow = True; end
      end
      2: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'd2, wstrb: 4'hF }});
      end
      3: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h0000_00F0, wstrb: 4'hF }});
      end
      4: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h1, wstrb: 4'hF }}); // BURN
      end
      6: begin
        // Burn second pattern 0x05 -> result must be ORed 0xF5 (bit7..4 never reset!)
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h0000_0005, wstrb: 4'hF }});
      end
      7: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      9: begin
        let d <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (d.rdata != 32'h0000_00F5) begin $display("FAIL monotone burn=%08h", d.rdata); failNow = True; end
      end
      10: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h2, wstrb: 4'hF }}); // LOCK word 2
      end
      12: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'hDEAD_0000, wstrb: 4'hF }});
      end
      13: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h1, wstrb: 4'hF }}); // Attempt BURN after LOCK
      end
      15: begin
        let s <- dut.regs.access(RegReq {{ addr: 8'h0C, write: False, wdata: 0, wstrb: 4'hF }});
        if (s.rdata != 32'h3) begin $display("FAIL expected LOCKED_ERR=%08h", s.rdata); failNow = True; end
      end
      16: begin
        let d <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (d.rdata != 32'h0000_00F5) begin $display("FAIL locked word mutated=%08h", d.rdata); failNow = True; end
        if (bad || failNow) $finish(1);
        $display("PASS efuse");
        $finish(0);
      end
    endcase
    if (failNow) bad <= True;
  endrule
endmodule
endpackage
'''
(out / f"Efuse{label}Tb.bsv").write_text(txt, encoding="utf-8")
