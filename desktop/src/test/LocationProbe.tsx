import { useLocation } from 'react-router-dom'

/** Muestra la URL actual para comprobar navegaciones en los tests. */
export default function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location">{location.pathname + location.search}</output>
}
