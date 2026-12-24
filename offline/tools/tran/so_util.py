import struct
def load(path):
    so = open(path, 'rb').read()
    phoff = struct.unpack_from('<Q', so, 0x20)[0]; phn = struct.unpack_from('<H', so, 0x38)[0]
    phe = struct.unpack_from('<H', so, 0x36)[0]
    segs = []
    for k in range(phn):
        o = phoff + k * phe
        if struct.unpack_from('<I', so, o)[0] == 1:
            flags = struct.unpack_from('<I', so, o + 4)[0]
            p_off, p_va, _, p_fsz, p_msz = struct.unpack_from('<QQQQQ', so, o + 8)
            segs.append((p_va, p_off, p_fsz, p_msz, flags))
    relmap = {}
    shoff = struct.unpack_from('<Q', so, 0x28)[0]; shn = struct.unpack_from('<H', so, 0x3c)[0]
    she = struct.unpack_from('<H', so, 0x3a)[0]
    for i in range(shn):
        o = shoff + i * she
        if struct.unpack_from('<I', so, o + 4)[0] == 4:
            off = struct.unpack_from('<Q', so, o + 24)[0]; size = struct.unpack_from('<Q', so, o + 32)[0]
            for j in range(size // 24):
                r_off, r_info, r_add = struct.unpack_from('<QQq', so, off + j * 24)
                if (r_info & 0xffffffff) == 1027:
                    relmap[r_off] = r_add
    return so, segs, relmap
def v2o(segs, va):
    for va0, off, fsz, msz, fl in segs:
        if va0 <= va < va0 + fsz:
            return off + va - va0
