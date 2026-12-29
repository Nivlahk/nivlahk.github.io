"""Recover Doom's EV_DoLockedDoor from compiled code and compare it with the real binary, case by case.
    python3 run_doom.py PATH/TO/DOOM/linuxdoom-1.10"""
import collections, json, subprocess, sys, struct
import recover as R, run_vertex as V
src = sys.argv[1]; out = []
for comp, opt in [('gcc', '-O0'), ('gcc', '-O1'), ('gcc', '-O2'), ('gcc', '-Os'), ('clang', '-O0'), ('clang', '-O2')]:
    exe = f'build/doom_{comp}{opt}'
    f = [comp, opt, '-w', '-std=gnu89', '-DNORMALUNIX', '-DLINUX', '-fno-pic', '-fno-inline', '-ffunction-sections', '-fno-stack-protector', '-fcf-protection=none', f'-I{src}', '-c']
    subprocess.run(f + [f'{src}/p_doors.c', '-o', exe + '_p_doors.o'], check=True)
    # EV_DoDoor lives in the same file: make it a weak symbol so the recording stub in harness.c replaces it
    subprocess.run(['objcopy', '--weaken-symbol=EV_DoDoor', exe + '_p_doors.o'], check=True)
    subprocess.run(['gcc', '-O1', '-w', '-DNORMALUNIX', '-DLINUX', '-fno-pic', f'-I{src}', '-c', 'doom/harness.c', '-o', exe + '_h.o'], check=True)
    subprocess.run(['gcc', '-static', '-no-pie', '-Wl,--gc-sections,--unresolved-symbols=ignore-all', exe + '_h.o', exe + '_p_doors.o', '-o', exe], check=True)
    native = [tuple(map(int, l.split())) for l in subprocess.run([exe], capture_output=True, text=True, check=True).stdout.splitlines()]
    img = R.Image(exe); rec = R.Recover(img, 'EV_DoLockedDoor'); text, st = rec.to_vertex()
    open(f'recovered/doom_{comp}{opt}.vertex', 'w').write('\n'.join(text) + '\n')
    m, prog, ok, paths = V.Machine(img), V.Program(text, rec), 0, collections.Counter()
    for k, (want, r, kind) in enumerate(native):
        m.start([k]); m.uc.emu_start(img.sym['setup'], V.STOP)
        prog.run(m, struct.unpack('<3Q', m.uc.mem_read(img.sym['args'], 24))); ret = m.result() & 0xffffffff
        m.start([ret]); m.uc.emu_start(img.sym['finish'], V.STOP)
        got = m.result(); ok += got - ((got >> 63) << 64) == want; paths[{0: 'refused, no call', 1: 'called EV_DoDoor', 2: 'called S_StartSound'}[kind]] += 1
    out.append(dict(compiler=comp, opt=opt, passed=ok, cases=len(native), paths=dict(paths), **st)); print(out[-1], flush=True)
json.dump(out, open('doom_results.json', 'w'), indent=0)
