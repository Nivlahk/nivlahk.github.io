"""Run a generated WGSL compute shader on a real WebGPU stack (wgpu -> naga -> SPIR-V -> Vulkan)."""
import numpy as np, wgpu

_dev = None


def device():
    global _dev
    if _dev is None:
        ad = wgpu.gpu.request_adapter_sync(power_preference='high-performance')
        _dev = ad.request_device_sync()
    return _dev


def run(src, inputs_list):
    d = device()
    mod = d.create_shader_module(code=src)          # naga parses and validates here
    pipe = d.create_compute_pipeline(layout='auto', compute={'module': mod, 'entry_point': 'main'})
    outs = []
    for inputs in inputs_list:
        arr = np.zeros(8, np.int32); arr[:4] = inputs
        buf = d.create_buffer_with_data(data=arr, usage=wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC)
        bg = d.create_bind_group(layout=pipe.get_bind_group_layout(0),
                                 entries=[{'binding': 0, 'resource': {'buffer': buf, 'offset': 0, 'size': 32}}])
        enc = d.create_command_encoder()
        p = enc.begin_compute_pass(); p.set_pipeline(pipe); p.set_bind_group(0, bg); p.dispatch_workgroups(1); p.end()
        d.queue.submit([enc.finish()])
        r = np.frombuffer(d.queue.read_buffer(buf), np.int32)
        assert r[6] == 1, 'shader never reached finish()'
        outs.append((tuple(int(x) for x in r[:4]), int(r[4]), int(r[5])))
    return outs
