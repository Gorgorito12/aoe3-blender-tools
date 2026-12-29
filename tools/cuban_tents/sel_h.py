# SPDX-License-Identifier: GPL-3.0-or-later
"""sel_h.py: the selection square of the small houses. The game draws it as wide as the ground mark (6.27 m, for the pegs), wider than a normal house's (6.00 m): this one is drawn SIDE metres wide inside the mark,
as the game does for the shrine (selection_square_64in128). Colour and line as in selection_square_128x128."""
from build_h import *
SIDE=4.7
def square():
    n=128; w=n*SIDE/(2*G.UPM*HX)/2; y,x=np.mgrid[:n,:n]+.5-n/2; d=np.abs(np.maximum(abs(x),abs(y))-w+1.3); o=np.zeros((n,n,4),np.uint8); o[...,:3]=(247,251,247); o[...,3]=(np.clip(1.8-d,0,1)*255).round(); return o
if __name__=='__main__': print(put('art/'+ART+N_+'_selection.ddt',ddt.write_dxt(square(),ddt.DXT3,refine=True)))
