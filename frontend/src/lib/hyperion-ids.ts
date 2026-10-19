// Hyperion-owned identifiers are a fixed prefix plus a lowercase canonical UUID.
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
export const HYPERION_GAME_ID = new RegExp(`^hyp_g_${UUID}$`);
export const HYPERION_RELEASE_ID = new RegExp(`^hyp_r_${UUID}$`);
// Account-scoped identity of an imported source record; never a catalog game.
export const HYPERION_SOURCE_ID = new RegExp(`^hyp_s_${UUID}$`);
