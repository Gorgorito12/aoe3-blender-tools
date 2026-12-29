# SPDX-License-Identifier: GPL-3.0-or-later
"""con_steps: the anim file's building steps as the game's own buildings have them (62 of the 96 stock ones): the shared stage 1, the shared stage 2, the shared stage 3 with the one model of this building attached."""
def con_steps(size,looks,own,box,sel):
    """looks: {prefix: file of its _con model}; own(prefix): its ground texture; box: (width,height[,x,z]) of the ground."""
    B='buildings\\constructions\\'; T=lambda k,v:f'\t<{k}>{v}</{k}>'
    def dec(tex,bump): return ['<decal>',T('effecttype','bump' if bump else 'default'),T('texture',tex),T('selectedtexture',sel)]+([T('bumptexture','shadows_selections\\flat_normal_black_spec')] if bump else [])+[T(k,f'{v:.2f}') for k,v in zip(('width','height','xoffset','zoffset'),box)]+['</decal>']
    ref=lambda f:['<assetreference type="GrannyModel">',T('file',f),'</assetreference>']; tab=lambda L,n=1:['\t'*n+l for l in L]; idle=lambda c:['<anim>','\tIdle',T('component',c),'</anim>']
    o=[]
    for i in (1,2): o+=['<submodel>',f'\tstage{i}']+tab(['<component>','\tscaffold']+tab(ref(f'{B}{size}_stage{i}')+dec(B+'2x2_construction_decal',True))+['</component>']+idle('scaffold'))+['</submodel>']
    for p,f in looks.items(): o+=['<submodel>',f'\t{p}con']+tab(['<attachment>','\traising']+tab(['<component>','\ttent']+tab(ref(f))+['</component>']+idle('tent'))+['</attachment>','<component>','\tscaffold']+tab(ref(f'{B}{size}_stage3')+dec(own(p),False)+['<attach a="raising" frombone="ATTACHPOINT" tobone="ATTACHPOINT" syncanims="0"/>'])+['</component>']+idle('scaffold'))+['</submodel>']
    return ''.join(f'\t{l}\n' for l in o)
