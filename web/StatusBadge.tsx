import { statusLabels, type Status } from './types';
import s from './StatusBadge.module.css';

export default function StatusBadge({ value }: { value: string }) {
  return (
    <span className={s.badge} data-status={value}>
      {statusLabels[value as Status] ?? value.replaceAll('_', ' ')}
    </span>
  );
}
