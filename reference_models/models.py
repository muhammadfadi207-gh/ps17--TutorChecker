


def ref_C01(vec: list[int]) -> list[int]:
    """2:4 active-high decoder with active-high enable: [EN, A1, A0] -> [Y0, Y1, Y2, Y3]."""
    enable, a1, a0 = vec
    if enable == 0:
        return [0, 0, 0, 0]
    outputs = [0, 0, 0, 0]
    idx = (a1 << 1) | a0
    outputs[idx] = 1
    return outputs


def ref_C02(vec: list[int]) -> list[int]:
    """3:8 active-low decoder: [A2, A1, A0] -> [Y0_n..Y7_n] (0 at selected index, else 1)."""
    a2, a1, a0 = vec
    outputs = [1] * 8
    idx = (a2 << 2) | (a1 << 1) | a0
    outputs[idx] = 0
    return outputs


def ref_C03(vec: list[int]) -> list[int]:
    """Function-on-decoder: F(A, B, C) = sum m(1, 2, 4, 7)."""
    a, b, c = vec
    minterm = (a << 2) | (b << 1) | c
    return [1] if minterm in {1, 2, 4, 7} else [0]


def ref_C04(vec: list[int]) -> list[int]:
    """4:2 priority encoder with valid flag: [I3, I2, I1, I0] -> [Y1, Y0, V], I3 highest."""
    i3, i2, i1, i0 = vec
    if i3 == 1:
        return [1, 1, 1]
    if i2 == 1:
        return [1, 0, 1]
    if i1 == 1:
        return [0, 1, 1]
    if i0 == 1:
        return [0, 0, 1]
    return [0, 0, 0]


def ref_C05(vec: list[int]) -> list[int]:
    """4-bit binary-to-Gray converter: [B3, B2, B1, B0] -> [G3, G2, G1, G0]."""
    b3, b2, b1, b0 = vec
    g3 = b3
    g2 = b3 ^ b2
    g1 = b2 ^ b1
    g0 = b1 ^ b0
    return [g3, g2, g1, g0]


def ref_C06(vec: list[int]) -> list[int]:
    """4:1 MUX: [S1, S0, D3, D2, D1, D0] -> [Y]."""
    s1, s0, d3, d2, d1, d0 = vec
    sel = (s1 << 1) | s0
    channels = [d0, d1, d2, d3]
    return [channels[sel]]


def ref_C07(vec: list[int]) -> list[int]:
    """Function-on-MUX: F(A, B, C) = sum m(1, 2, 6, 7)."""
    a, b, c = vec
    minterm = (a << 2) | (b << 1) | c
    return [1] if minterm in {1, 2, 6, 7} else [0]


def ref_C08(seq: list[int]) -> list[list[int]]:
    """Overlapping Mealy sequence detector for '101': input [x] stream -> list of [z]."""
    history: list[int] = []
    outputs: list[list[int]] = []
    for bit in seq:
        history.append(bit)
        matched = len(history) >= 3 and history[-3:] == [1, 0, 1]
        outputs.append([1 if matched else 0])
    return outputs


def ref_C09(seq: list[int]) -> list[list[int]]:
    """Mod-6 synchronous up-counter with enable: input [en] stream -> list of [Q2, Q1, Q0]."""
    count = 0
    outputs: list[list[int]] = []
    for en in seq:
        if en == 1:
            count = (count + 1) % 6
        q2 = (count >> 2) & 1
        q1 = (count >> 1) & 1
        q0 = count & 1
        outputs.append([q2, q1, q0])
    return outputs


def ref_C10(seq: list[int]) -> list[list[int]]:
    """15-unit coin vending machine (Mealy): x=0 -> +5, x=1 -> +10; dispense z=1 at >=15 & reset."""
    credit = 0
    outputs: list[list[int]] = []
    for coin in seq:
        credit += 10 if coin == 1 else 5
        if credit >= 15:
            outputs.append([1])
            credit = 0
        else:
            outputs.append([0])
    return outputs


REFERENCE_MODELS = {
    "C01": ref_C01,
    "C02": ref_C02,
    "C03": ref_C03,
    "C04": ref_C04,
    "C05": ref_C05,
    "C06": ref_C06,
    "C07": ref_C07,
    "C08": ref_C08,
    "C09": ref_C09,
    "C10": ref_C10,
}