/** A row of the topic `devices`: a phone or browser that may control the PC (contracts 8, `admin devices`). */
export type DeviceRow = {
  id: string; label: string; door: 'tg' | 'web'; phone: boolean; origin: string; browser: string | null; last_used: number | null; this: boolean;
};

/** A line of `vpc.audit` (contracts 16). */
export type AuditRow = { seq: number; ts: number; device: string | null; label: string | null; ev: string; detail: Record<string, unknown> };
