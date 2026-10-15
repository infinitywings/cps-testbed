"""Control program for conveyor_demo, run with plc_mqtt.py.

S1 starts, S2 (NC) stops. While running: belt M1 and lamp P1 on, and the
creator K1 drops a new part every 4 s. Each part that interrupts the light
barrier B1 is counted. AUTO_START lets a test run without pressing S1.
"""
AUTO_START = True
PART_INTERVAL_S = 4.0
PULSE_S = 0.3


def setup(st):
    st.running = AUTO_START
    st.parts_created = 0
    st.parts_counted = 0
    st.next_part_at = 1.0


def cycle(i, o, st, dt):
    if st.rising("S1"):
        st.running = True
    if st.falling("S2"):       # NC stop button pressed (edge, so a not-yet-received S2 doesn't count)
        st.running = False

    o.M1 = st.running
    o.P1 = st.running

    o.K1 = False
    if st.running and st.t >= st.next_part_at:
        o.K1 = st.t < st.next_part_at + PULSE_S
        if not o.K1:
            st.parts_created += 1
            st.next_part_at += PART_INTERVAL_S

    # B1 is NC (1 = beam free): a part entering the beam is a falling edge. Inputs read
    # False until PLC-Lab first publishes them, so the start-up edge is a rising one
    # and is never counted.
    if st.falling("B1"):
        st.parts_counted += 1
