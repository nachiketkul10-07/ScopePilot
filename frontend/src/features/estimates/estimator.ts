export type TShirtSize = 'S' | 'M' | 'L' | 'XL';
export type CurrencyCode = 'USD' | 'INR' | 'EUR' | 'GBP';

export const TSHIRT_HOURS: Record<TShirtSize, number> = {
  S: 4,
  M: 10,
  L: 20,
  XL: 36,
};

export const CURRENCY_SYMBOL: Record<CurrencyCode, string> = {
  USD: '$',
  INR: '₹',
  EUR: '€',
  GBP: '£',
};

export interface DeliverableEstimate {
  size: TShirtSize;
  hours: number;
  custom?: boolean;
}

export interface ChangeEstimate {
  size: TShirtSize;
  hours: number;
  custom?: boolean;
}

export interface ProjectEstimateConfig {
  hourlyRate: number;
  hoursPerDay: number;
  currency: CurrencyCode;
  deliverables: Record<string, DeliverableEstimate>;
  changes: Record<string, ChangeEstimate>;
}

const STORAGE_PREFIX = 'scopepilot_estimates_v1:';

const DEFAULT_CONFIG: ProjectEstimateConfig = {
  hourlyRate: 50,
  hoursPerDay: 6,
  currency: 'USD',
  deliverables: {},
  changes: {},
};

export function inferDefaultSize(label: string): TShirtSize {
  const lower = label.toLowerCase();
  if (/payment|checkout|gateway|delivery|logistics|admin|dashboard|auth|login|account|multi|subscription|api|integration|booking/.test(lower)) {
    return 'L';
  }
  if (/catalog|product|cart|order|email|notification|confirm|filter|search|inventory|profile|report/.test(lower)) {
    return 'M';
  }
  if (/mobile|app|portal|marketplace|analytics|cms/.test(lower)) {
    return 'XL';
  }
  return 'S';
}

export function loadEstimateConfig(requestId: string): ProjectEstimateConfig {
  try {
    const raw = localStorage.getItem(`${STORAGE_PREFIX}${requestId}`);
    if (!raw) return { ...DEFAULT_CONFIG, deliverables: {}, changes: {} };
    const parsed = JSON.parse(raw) as Partial<ProjectEstimateConfig>;
    return {
      hourlyRate: typeof parsed.hourlyRate === 'number' && parsed.hourlyRate >= 0 ? parsed.hourlyRate : DEFAULT_CONFIG.hourlyRate,
      hoursPerDay: typeof parsed.hoursPerDay === 'number' && parsed.hoursPerDay >= 1 ? parsed.hoursPerDay : DEFAULT_CONFIG.hoursPerDay,
      currency: parsed.currency && parsed.currency in CURRENCY_SYMBOL ? parsed.currency : DEFAULT_CONFIG.currency,
      deliverables: parsed.deliverables && typeof parsed.deliverables === 'object' ? parsed.deliverables : {},
      changes: parsed.changes && typeof parsed.changes === 'object' ? parsed.changes : {},
    };
  } catch {
    return { ...DEFAULT_CONFIG, deliverables: {}, changes: {} };
  }
}

export function saveEstimateConfig(requestId: string, config: ProjectEstimateConfig): void {
  try {
    localStorage.setItem(`${STORAGE_PREFIX}${requestId}`, JSON.stringify(config));
    window.dispatchEvent(new CustomEvent('scopepilot:estimates-updated', { detail: { requestId } }));
  } catch {
    // Ignore storage quota errors silently
  }
}

export function getDeliverableEstimate(
  config: ProjectEstimateConfig,
  deliverableKey: string,
  deliverableName: string,
): DeliverableEstimate {
  const existing = config.deliverables[deliverableKey];
  if (existing && typeof existing.hours === 'number' && existing.hours >= 0) {
    return existing;
  }
  const size = inferDefaultSize(deliverableName);
  return { size, hours: TSHIRT_HOURS[size] };
}

export function getChangeEstimate(
  config: ProjectEstimateConfig,
  changeId: string,
  title: string,
  description: string,
  kind: string,
): ChangeEstimate {
  const existing = config.changes[changeId];
  if (existing && typeof existing.hours === 'number') {
    return existing;
  }
  if (kind === 'unchanged') {
    return { size: 'S', hours: 0 };
  }
  const baseSize = inferDefaultSize(`${title} ${description}`);
  const hours = kind === 'removal' ? -TSHIRT_HOURS[baseSize] : kind === 'modification' ? Math.max(4, Math.round(TSHIRT_HOURS[baseSize] * 0.6)) : TSHIRT_HOURS[baseSize];
  return { size: baseSize, hours };
}

export function hoursToDays(hours: number, hoursPerDay: number): number {
  const safeDay = Math.max(1, hoursPerDay);
  if (hours === 0) return 0;
  const sign = hours < 0 ? -1 : 1;
  return sign * Math.ceil(Math.abs(hours) / safeDay);
}

export function formatMoney(amount: number, currency: CurrencyCode): string {
  const symbol = CURRENCY_SYMBOL[currency];
  const locale = currency === 'INR' ? 'en-IN' : 'en-US';
  const sign = amount < 0 ? '-' : '';
  return `${sign}${symbol}${Math.abs(Math.round(amount)).toLocaleString(locale)}`;
}

export function formatSignedDelta(hours: number, config: ProjectEstimateConfig): {
  hoursText: string;
  daysText: string;
  costText: string;
} {
  const prefix = hours > 0 ? '+' : '';
  const days = hoursToDays(hours, config.hoursPerDay);
  const cost = hours * config.hourlyRate;
  return {
    hoursText: `${prefix}${hours} hr${Math.abs(hours) === 1 ? '' : 's'}`,
    daysText: `${days > 0 ? '+' : ''}${days} day${Math.abs(days) === 1 ? '' : 's'}`,
    costText: `${hours > 0 ? '+' : ''}${formatMoney(cost, config.currency)}`,
  };
}

export function summarizeDeliverables(
  deliverables: { id: string; code: string; name: string }[],
  config: ProjectEstimateConfig,
): { totalHours: number; totalDays: number; totalCost: number } {
  const totalHours = deliverables.reduce((sum, dl) => {
    const est = getDeliverableEstimate(config, dl.code || dl.id, dl.name);
    return sum + est.hours;
  }, 0);
  return {
    totalHours,
    totalDays: hoursToDays(totalHours, config.hoursPerDay),
    totalCost: totalHours * config.hourlyRate,
  };
}
