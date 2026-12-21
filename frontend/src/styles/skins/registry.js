import mist from './mist'
import ink from './ink'
import night from './night'
import jelly from './jelly'
import blueprint from './blueprint'
import pixel from './pixel'
import swiss from './swiss'
import neon from './neon'

export const skins = [mist, ink, night, jelly, blueprint, pixel, swiss, neon].map((skin, index) => ({
  ...skin,
  no: String(index + 1).padStart(2, '0'),
}))

export function findSkin(id) {
  return skins.find((skin) => skin.id === id)
}
