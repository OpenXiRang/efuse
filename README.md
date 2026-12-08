# efuse

One-Time Programmable (OTP) Monotone eFuse Controller IP (`RegIf` APB4 slave).

## Features

- Monotone OR-only fuse burning (`fuse[i] <= fuse[i] | wdata`): blown `1` bits can never revert to `0`.
- Irreversible per-word write lock (`lock_mask` bit `0 -> 1` sticky): locked words reject further `BURN` attempts with `LOCKED_ERR`.
- Parameterized `words` array and optional parity/ECC check bits (`ecc` feature).
