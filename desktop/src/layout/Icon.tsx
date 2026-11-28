// Iconos de línea propios (24×24, trazo 1.75): el plan no incluye librería de iconos.
const PATHS = {
  overview: 'M4 11.5 12 4l8 7.5V20h-5.5v-5h-5v5H4z',
  graph: 'M12 5.5 6 17.5m6-12 6 12M6.5 18h11M12 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM5.5 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm13 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',
  profiles:
    'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6.5 9c0-3.3 2.9-5.5 6.5-5.5s6.5 2.2 6.5 5.5M16 4.3a3.5 3.5 0 0 1 0 6.4m2.5 4.3c1.8.8 3 2.4 3 5',
  memories:
    'M4 6.5C4 5.1 7.6 4 12 4s8 1.1 8 2.5S16.400 9 12 9 4 7.900 4 6.500Zm0 0v11C4 18.900 7.600 20 12 20s8-1.100 8-2.500v-11M4 12c0 1.400 3.600 2.500 8 2.500s8-1.100 8-2.500',
  models:
    'M8 8h8v8H8zM10 4v4m4-4v4m-4 8v4m4-4v4M4 10h4m-4 4h4m8-4h4m-4 4h4',
  benchmarks: 'M4 20V11h4v9zm6 0V4h4v16zm6 0v-6h4v6z',
  settings:
    'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm7.500 3c0-.500 0-1-.100-1.400l2-1.500-2-3.400-2.300.900a7.500 7.500 0 0 0-2.400-1.400L14.300 3H9.700l-.400 2.200a7.500 7.500 0 0 0-2.400 1.400l-2.300-.900-2 3.400 2 1.500a7.600 7.600 0 0 0 0 2.800l-2 1.500 2 3.400 2.300-.900a7.500 7.500 0 0 0 2.400 1.400l.400 2.200h4.600l.400-2.200a7.500 7.500 0 0 0 2.400-1.400l2.300.900 2-3.400-2-1.500c.100-.400.100-.900.100-1.400Z',
  retry: 'M20 5v5h-5M4 19v-5h5m10.500-4A8 8 0 0 0 5.600 8M4.500 14a8 8 0 0 0 13.900 2',
} as const

export type IconName = keyof typeof PATHS

type IconProps = {
  name: IconName
  className?: string
}

export default function Icon({ name, className = 'size-5' }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  )
}
