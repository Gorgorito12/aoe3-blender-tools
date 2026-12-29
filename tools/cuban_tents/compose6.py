# SPDX-License-Identifier: GPL-3.0-or-later
"""compose6.py: the two tent buildings the team chose, at the size of the ordinary ones."""
import compose as K, compose2 as K2, compose3 as K3, compose4 as K4
from compose4 import *

MS='buildings\\stables\\med\\age_%d\\med_stables_age%d'; MB='buildings\\barracks\\med\\age_%d\\med_barracks_age%d'
def ordinary(k,a):
    """The game's own building, with where its flag pole ends."""
    m=whole(k%(a,a)); best=None
    for P,U,T,tx in split(k%(a,a))[1]:
        d=np.ptp(P,axis=0)
        if d[2]>3 and max(d[0],d[1])<.5 and (best is None or d[2]>best[1]): best=(P[P[:,2]>P[:,2].max()-.2].mean(0),d[2])
    m.pole=best; return m
