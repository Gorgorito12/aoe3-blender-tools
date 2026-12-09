# Straw hat

A reusable Wars of Liberty accessory with a woven brim and recessed crown. The model
has 60 triangles and two 512 × 512 textures.

![Straw hat from the front and above](preview.png)

## Files

- [Model](art/WoL/props/straw_hat/straw_hat.gr2)
- [Diffuse texture](art/WoL/props/straw_hat/straw_hat.ddt)
- [Bump map](art/WoL/props/straw_hat/straw_hat_b.ddt)

## Attach it to a unit

Copy the art directory from this folder into the mod without changing the layout.
In the receiving unit's animation XML, declare the hat as an attachment.

```xml
<attachment>straw_hat
  <definebone>StrawHatMount</definebone>
  <component>straw_hat_mesh
    <assetreference type="GrannyModel">
      <file>WoL\props\straw_hat\straw_hat</file>
    </assetreference>
  </component>
  <anim>Idle<component>straw_hat_mesh</component></anim>
</attachment>
```

Declare the receiving socket with definebone. Add the attachment to the animation
entries where the hat should appear. Replace HeadHatSocket with the receiving
unit's bone name.

```xml
<attach a="straw_hat" frombone="StrawHatMount" tobone="HeadHatSocket" syncanims="0"/>
```

The StrawHatMount pivot is centered at the base of the crown, with +Y up and −Z
forward in the GR2. Fit the receiving socket to the head's position and scale.
The hat has its own texture paths and works as a standard art attachment.

## Integración en español

Copia la carpeta de arte al mod y conserva sus rutas. Usa el ejemplo de arriba
en el XML de animación y reemplaza HeadHatSocket por el hueso de la unidad
donde irá el sombrero. StrawHatMount es el pivote del accesorio y está en el
centro de la base de la copa. Ajusta el montaje al esqueleto de la unidad.
