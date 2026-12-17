def _find_index(table, name):
    matches = table.index[table["name"] == name].tolist()

    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one element named {name}, "
            f"found {len(matches)}"
        )

    return matches[0]


def apply_flexibility_dispatch(net, individual_setpoints_kw):
    """
    Map FlexAbility DER setpoints [kW] to pandapower [MW].

    FlexAbility convention:
        + power = consumption / charging
        - power = generation / discharging
    """

    # Stationary battery
    b1 = _find_index(net.storage, "B1")
    net.storage.at[b1, "p_mw"] = (
        float(individual_setpoints_kw["B1"]) / 1000.0
    )

    # EV
    ev1 = _find_index(net.storage, "EV1")
    net.storage.at[ev1, "p_mw"] = (
        float(individual_setpoints_kw["EV1"]) / 1000.0
    )

    # PV
    pv_kw = float(individual_setpoints_kw["PV1"])

    if pv_kw > 1e-9:
        raise ValueError(
            f"PV1 FlexAbility setpoint should be <= 0 kW, got {pv_kw}"
        )

    pv1 = _find_index(net.sgen, "PV1")
    net.sgen.at[pv1, "p_mw"] = -pv_kw / 1000.0

    # Household
    h_kw = float(individual_setpoints_kw["H1"])

    if h_kw < -1e-9:
        raise ValueError(
            f"H1 load setpoint should be >= 0 kW, got {h_kw}"
        )

    h1 = _find_index(net.load, "H1")
    net.load.at[h1, "p_mw"] = h_kw / 1000.0

    # Heat pump
    hp_kw = float(individual_setpoints_kw["HP1"])

    if hp_kw < -1e-9:
        raise ValueError(
            f"HP1 load setpoint should be >= 0 kW, got {hp_kw}"
        )

    hp1 = _find_index(net.load, "HP1")
    net.load.at[hp1, "p_mw"] = hp_kw / 1000.0

    return {
        "B1_mw": net.storage.at[b1, "p_mw"],
        "EV1_mw": net.storage.at[ev1, "p_mw"],
        "PV1_mw": net.sgen.at[pv1, "p_mw"],
        "H1_mw": net.load.at[h1, "p_mw"],
        "HP1_mw": net.load.at[hp1, "p_mw"],
    }