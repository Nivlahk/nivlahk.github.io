@group(0) @binding(0) var<storage, read_write> io: array<i32, 8>;
var<private> v: array<i32, 4>;
var<private> h: i32;
var<private> jc: array<i32, 4>;
var<private> unw: i32;
var<private> ukind: i32;

fn finish(halted: i32) {
    io[0] = v[0]; io[1] = v[1]; io[2] = v[2]; io[3] = v[3];
    io[4] = h; io[5] = halted; io[6] = 1;
}

@compute @workgroup_size(1)
fn main() {
    v[0] = io[0]; v[1] = io[1]; v[2] = io[2]; v[3] = io[3];
    loop {
        jc[2] += 1;
        if (jc[2] > 6) { finish(1); return; }
        loop {
            if (v[3] < 70) {
                v[2] = (v[1] * 65 + 17) % 97;
                h = (h * 31 + v[2]) % 1000003;
                if (v[0] % 3 == 2) {
                    v[1] = (v[2] * 13 + 93) % 97;
                    h = (h * 31 + v[1]) % 1000003;
                    loop {
                        jc[3] += 1;
                        if (jc[3] > 6) { finish(1); return; }
                        if (v[2] < 26) {
                            if (v[1] % 3 == 1) {
                                v[2] = (v[0] * 71 + 1) % 97;
                                h = (h * 31 + v[2]) % 1000003;
                                unw = 1; ukind = 0;
                                break;
                            } else {
                                if (v[3] % 5 == 0) {
                                    v[3] = (v[2] * 32 + 93) % 97;
                                    h = (h * 31 + v[3]) % 1000003;
                                    continue;
                                } else {
                                    continue;
                                }
                            }
                        } else {
                            if (v[0] < 56) {
                                if (v[1] % 3 == 0) {
                                    v[0] = (v[2] * 66 + 62) % 97;
                                    h = (h * 31 + v[0]) % 1000003;
                                    unw = 2; ukind = 1;
                                    break;
                                } else {
                                    unw = 2; ukind = 1;
                                    break;
                                }
                            } else {
                                if (v[0] % 5 == 1) {
                                    v[2] = (v[3] * 12 + 76) % 97;
                                    h = (h * 31 + v[2]) % 1000003;
                                    unw = 1; ukind = 0;
                                    break;
                                } else {
                                    v[2] = (v[1] * 38 + 23) % 97;
                                    h = (h * 31 + v[2]) % 1000003;
                                    if (v[1] < 62) {
                                        v[2] = (v[3] * 9 + 11) % 97;
                                        h = (h * 31 + v[2]) % 1000003;
                                        unw = 1; ukind = 0;
                                        break;
                                    } else {
                                        unw = 2; ukind = 1;
                                        break;
                                    }
                                }
                            }
                        }
                        break;
                    }
                    if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
                } else {
                    unw = 1; ukind = 1;
                    break;
                }
            } else {
                break;
            }
            break;
        }
        if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
        jc[1] += 1;
        if (jc[1] > 6) { finish(1); return; }
        loop {
            jc[0] += 1;
            if (jc[0] > 6) { finish(1); return; }
            if (v[1] % 2 == 1) {
                continue;
            } else {
                finish(0); return;
            }
            break;
        }
        break;
    }
    finish(0);
}
