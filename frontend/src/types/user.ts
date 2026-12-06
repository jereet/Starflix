export interface User {
  id: string
  displayName: string
}

export interface UsersResponse {
  items: User[]
  total: number
}

const VALID_USER_ID_REGEX = /^usr_(000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$/

export function isValidUserId(value: string): boolean {
  return VALID_USER_ID_REGEX.test(value)
}
