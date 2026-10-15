import {
  type AccountRequestScope,
  apiUrl,
  invalidateClientSession,
  jsonRequest,
  unscopedJsonRequest,
} from "./api";
export interface AccountIdentity {
  steam_id: string;
  account_incarnation: string;
}
export function validateIdentity(value: unknown): AccountIdentity {
  if (
    !value ||
    typeof value !== "object" ||
    !("steam_id" in value) ||
    typeof value.steam_id !== "string" ||
    !/^[0-9]+$/.test(value.steam_id) ||
    !("account_incarnation" in value) ||
    typeof value.account_incarnation !== "string" ||
    !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value.account_incarnation)
  )
    throw new Error("Invalid account identity response");
  return { steam_id: value.steam_id, account_incarnation: value.account_incarnation };
}
export async function getMe(signal?: AbortSignal): Promise<AccountIdentity> {
  return validateIdentity(await unscopedJsonRequest<unknown>("/me", { signal }));
}
export async function logout(scope: AccountRequestScope): Promise<void> {
  await jsonRequest<void>("/auth/logout", { method: "POST" }, scope);
}
export function steamLoginUrl(): string {
  return apiUrl("/auth/steam/login");
}
