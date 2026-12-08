import type { User } from '../../types/user'

const SEEDED_USERS: User[] = [
  { id: 'usr_0001', displayName: 'Alice Smith' },
  { id: 'usr_0002', displayName: 'Bruno Diaz' },
  { id: 'usr_0003', displayName: 'Carla Gomez' },
  { id: 'usr_0004', displayName: 'Diego Ruiz' },
  { id: 'usr_0005', displayName: 'Elena Paz' },
  { id: 'usr_0006', displayName: 'Facundo Vera' },
  { id: 'usr_0007', displayName: 'Gabriela Nunez' },
  { id: 'usr_0008', displayName: 'Hernan Soto' },
  { id: 'usr_0009', displayName: 'Irene Castro' },
  { id: 'usr_0010', displayName: 'Julia Mendez' },
]

const FIRST_NAMES = [
  'Lucía',
  'Martín',
  'Sofía',
  'Mateo',
  'Valentina',
  'Nicolás',
  'Camila',
  'Tomás',
  'Agustina',
  'Joaquín',
  'Milagros',
  'Federico',
  'Florencia',
  'Santiago',
  'Paula',
  'Lucas',
]

const LAST_NAMES = [
  'Fernández',
  'Quiroga',
  'Herrera',
  'Romero',
  'Torres',
  'Acosta',
  'Benítez',
  'Medina',
  'Suárez',
  'Vega',
  'Navarro',
  'Molina',
  'Peralta',
  'Rojas',
  'Silva',
  'Ortiz',
]

const TOTAL_CATALOG_USERS = 2000

function buildCatalogUsers(): User[] {
  const users: User[] = [...SEEDED_USERS]
  for (let i = SEEDED_USERS.length + 1; i <= TOTAL_CATALOG_USERS; i += 1) {
    const id = `usr_${String(i).padStart(4, '0')}`
    const first = FIRST_NAMES[(i - 1) % FIRST_NAMES.length]
    const last = LAST_NAMES[Math.floor((i - 1) / FIRST_NAMES.length) % LAST_NAMES.length]
    users.push({ id, displayName: `${first} ${last}` })
  }
  return users
}

export const FIXTURE_USERS: User[] = buildCatalogUsers()
