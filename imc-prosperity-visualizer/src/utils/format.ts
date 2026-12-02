import { format } from 'date-fns';

export function formatNumber(value: number, decimals: number = 0): string {
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: decimals > 0 ? decimals : 0,
    maximumFractionDigits: decimals > 0 ? decimals : 0,
  });
}

export function formatTimestamp(timestamp: string): string {
  return format(Date.parse(timestamp), 'yyyy-MM-dd HH:mm:ss') + ' (local time)';
}

const MAX_WORKSPACE_LABEL_LENGTH = 32;

export function deriveWorkspaceLabelFromFilename(filename: string | null | undefined): string {
  if (!filename) {
    return '';
  }
  const trimmed = filename.trim();
  if (trimmed.length === 0) {
    return '';
  }
  const firstName = trimmed.split(',')[0].trim();
  const withoutQuery = firstName.split(/[?#]/)[0];
  const withoutPath = withoutQuery.split(/[\\/]/).pop() ?? withoutQuery;
  let label: string;
  try {
    label = decodeURIComponent(withoutPath);
  } catch {
    label = withoutPath;
  }
  label = label.replace(/\.(log|json|txt)$/i, '').trim();
  if (label.length === 0) {
    return '';
  }
  if (label.length > MAX_WORKSPACE_LABEL_LENGTH) {
    return label.slice(0, MAX_WORKSPACE_LABEL_LENGTH - 1).trimEnd() + '…';
  }
  return label;
}
