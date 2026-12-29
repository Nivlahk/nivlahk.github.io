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
        if (v[3] < 63) {
            v[0] = (v[2] * 54 + 50) % 97;
            h = (h * 31 + v[0]) % 1000003;
            loop {
                jc[2] += 1;
                if (jc[2] > 6) { finish(1); return; }
                loop {
                    jc[1] += 1;
                    if (jc[1] > 6) { finish(1); return; }
                    if (v[3] < 59) {
                        loop {
                            jc[3] += 1;
                            if (jc[3] > 6) { finish(1); return; }
                            if (v[0] < 45) {
                                v[1] = (v[3] * 86 + 90) % 97;
                                h = (h * 31 + v[1]) % 1000003;
                                continue;
                            } else {
                                if (v[2] < 37) {
                                    unw = 2; ukind = 1;
                                    break;
                                } else {
                                    v[3] = (v[0] * 76 + 80) % 97;
                                    h = (h * 31 + v[3]) % 1000003;
                                    unw = 1; ukind = 1;
                                    break;
                                }
                            }
                            break;
                        }
                        if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
                    } else {
                        v[0] = (v[0] * 66 + 35) % 97;
                        h = (h * 31 + v[0]) % 1000003;
                        unw = 2; ukind = 0;
                        break;
                    }
                    break;
                }
                if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
                break;
            }
            if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
        } else {
            break;
        }
        break;
    }
    loop {
        jc[0] += 1;
        if (jc[0] > 6) { finish(1); return; }
        if (v[3] < 71) {
            loop {
                jc[1] += 1;
                if (jc[1] > 6) { finish(1); return; }
                if (v[3] < 59) {
                    loop {
                        jc[3] += 1;
                        if (jc[3] > 6) { finish(1); return; }
                        if (v[0] < 45) {
                            v[1] = (v[3] * 86 + 90) % 97;
                            h = (h * 31 + v[1]) % 1000003;
                            continue;
                        } else {
                            if (v[2] < 37) {
                                jc[2] += 1;
                                if (jc[2] > 6) { finish(1); return; }
                                unw = 1; ukind = 1;
                                break;
                            } else {
                                v[3] = (v[0] * 76 + 80) % 97;
                                h = (h * 31 + v[3]) % 1000003;
                                unw = 1; ukind = 1;
                                break;
                            }
                        }
                        break;
                    }
                    if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
                } else {
                    v[0] = (v[0] * 66 + 35) % 97;
                    h = (h * 31 + v[0]) % 1000003;
                    unw = 1; ukind = 1;
                    break;
                }
                break;
            }
            if (unw > 0) { unw -= 1; if (unw == 0 && ukind == 1) { continue; } break; }
        } else {
            finish(0); return;
        }
        break;
    }
    finish(0);
}
