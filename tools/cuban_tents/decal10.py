# SPDX-License-Identifier: GPL-3.0-or-later
"""decal10.py: the stable's ground with the marks of the pegs of now (one less, two moved). The barracks' one does not change."""
from decal9 import *; import tents10 as T10
m=T10.stable10(); marks('stable_ground7.png',STABLE,[(*(r[2]-(r[2]-r[1])*[1,1,0]/np.linalg.norm((r[2]-r[1])[:2])*.12)[:2],r[0]) for r in m.ropes if r[2][2]<1],'stable_ground10.png',np.random.RandomState(3))
