import { Check, ChevronDown } from 'lucide-react';
import {
  useCallback,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
  type HTMLAttributes,
  type KeyboardEvent,
  type RefObject,
} from 'react';
import s from './Dropdown.module.css';

export function DropdownPanel({
  anchor,
  align = 'start',
  minWidth = 184,
  onDismiss,
  className,
  ...props
}: HTMLAttributes<HTMLDivElement> & {
  anchor: RefObject<HTMLButtonElement | null>;
  align?: 'start' | 'end';
  minWidth?: number;
  onDismiss: () => void;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const trigger = anchor.current;
    const panel = panelRef.current;
    if (!trigger || !panel) return;

    const viewport = window.visualViewport;
    const inset = 8;
    const gap = 6;
    function position() {
      if (!trigger || !panel) return;
      const rect = trigger.getBoundingClientRect();
      const left = (viewport?.offsetLeft ?? 0) + inset;
      const top = (viewport?.offsetTop ?? 0) + inset;
      const right = left + (viewport?.width ?? document.documentElement.clientWidth) - inset * 2;
      const bottom = top + (viewport?.height ?? window.innerHeight) - inset * 2;
      const width = Math.min(Math.max(rect.width, minWidth), right - left);
      const preferredLeft = align === 'end' ? rect.right - width : rect.left;
      panel.style.width = `${width}px`;
      panel.style.left = `${Math.min(Math.max(preferredLeft, left), right - width)}px`;

      const below = Math.max(0, bottom - rect.bottom - gap);
      const above = Math.max(0, rect.top - top - gap);
      const contentHeight = panel.scrollHeight + 2;
      const opensAbove = below < Math.min(contentHeight, 288) && above > below;
      panel.style.maxHeight = `${Math.min(288, opensAbove ? above : below)}px`;
      panel.style.top = `${opensAbove ? rect.top - gap - panel.offsetHeight : rect.bottom + gap}px`;
    }
    function onScroll(event: Event) {
      if (!(event.target instanceof Node) || !panel?.contains(event.target)) position();
    }
    function dismissOnPointer(event: PointerEvent) {
      const target = event.target;
      if (target instanceof Node && !trigger?.contains(target) && !panel?.contains(target))
        onDismiss();
    }
    position();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(position);
    observer?.observe(trigger);
    observer?.observe(panel);
    window.addEventListener('resize', position);
    window.addEventListener('scroll', onScroll, { capture: true, passive: true });
    viewport?.addEventListener('resize', position);
    viewport?.addEventListener('scroll', position);
    document.addEventListener('pointerdown', dismissOnPointer, true);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', onScroll, true);
      viewport?.removeEventListener('resize', position);
      viewport?.removeEventListener('scroll', position);
      document.removeEventListener('pointerdown', dismissOnPointer, true);
    };
  }, [anchor, align, minWidth, onDismiss]);
  return (
    <div ref={panelRef} className={[s.panel, className].filter(Boolean).join(' ')} {...props} />
  );
}

type Option<Value> = { value: Value; label: string };

export function Dropdown<Value extends string>({
  label,
  value,
  options,
  onChange,
  className,
  name,
}: {
  label: string;
  value: Value;
  options: readonly Option<Value>[];
  onChange: (value: NoInfer<Value>) => void;
  className?: string;
  name?: string;
}) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const activeItem = useRef<HTMLDivElement>(null);
  const search = useRef({ text: '', time: 0 });
  const [open, setOpen] = useState(false);
  const [activeValue, setActiveValue] = useState(value);
  const selected = options.find((option) => option.value === value);
  const activeIndex = options.findIndex((option) => option.value === activeValue);
  const active = options[activeIndex];
  const close = useCallback(() => {
    search.current.text = '';
    setOpen(false);
  }, []);
  useLayoutEffect(() => {
    const item = activeItem.current;
    const list = item?.parentElement;
    if (!open || !item || !list) return;
    if (item.offsetTop < list.scrollTop) list.scrollTop = item.offsetTop;
    const bottom = item.offsetTop + item.offsetHeight;
    if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
  }, [open, activeIndex]);

  function show(next = selected ?? options[0]) {
    if (!next) return;
    setActiveValue(next.value);
    setOpen(true);
  }
  function choose(option: Option<Value> | undefined) {
    close();
    if (option && option.value !== value) onChange(option.value);
  }
  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp': {
        event.preventDefault();
        if (!open) {
          show();
        } else {
          const next = activeIndex + (event.key === 'ArrowDown' ? 1 : -1);
          if (options[next]) setActiveValue(options[next].value);
        }
        return;
      }
      case 'Home':
      case 'End':
        event.preventDefault();
        show(event.key === 'Home' ? options[0] : options.at(-1));
        return;
      case 'Enter':
      case ' ':
        event.preventDefault();
        if (open) choose(active);
        else show();
        return;
      case 'Escape':
        if (open) {
          event.preventDefault();
          event.stopPropagation();
          close();
        }
        return;
      case 'Tab':
        if (open) choose(active);
        return;
    }
    if (event.key.length !== 1 || event.altKey || event.ctrlKey || event.metaKey) return;
    const now = Date.now();
    const key = event.key.toLocaleLowerCase();
    const prior = now - search.current.time < 650 ? search.current.text : '';
    const repeated = prior === key;
    const text = repeated ? key : prior + key;
    search.current = { text, time: now };
    const start = open ? activeIndex : options.indexOf(selected ?? options[0]);
    const match = (
      repeated || !prior ? [...options.slice(start + 1), ...options.slice(0, start + 1)] : options
    ).find((option) => option.label.toLocaleLowerCase().startsWith(text));
    if (match) {
      event.preventDefault();
      show(match);
    }
  }
  function dismissOnBlur(event: FocusEvent<HTMLDivElement>) {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
  }

  return (
    <div className={[s.field, className].filter(Boolean).join(' ')} onBlur={dismissOnBlur}>
      <label id={`${id}-label`} htmlFor={id}>
        {label}
      </label>
      <button
        ref={trigger}
        type="button"
        id={id}
        className={s.trigger}
        role="combobox"
        aria-labelledby={`${id}-label`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? `${id}-options` : undefined}
        aria-activedescendant={open && active ? `${id}-option-${activeIndex}` : undefined}
        onKeyDown={onKeyDown}
        onClick={() => {
          trigger.current?.focus({ preventScroll: true });
          if (open) close();
          else show();
        }}
      >
        <span className={s.value}>{selected?.label ?? value}</span>
        <ChevronDown className={s.chevron} size={16} aria-hidden="true" />
      </button>
      {name && <input type="hidden" name={name} value={value} />}
      {open && (
        <DropdownPanel
          id={`${id}-options`}
          role="listbox"
          aria-labelledby={`${id}-label`}
          anchor={trigger}
          onDismiss={close}
        >
          {options.map((option, index) => (
            <div
              ref={index === activeIndex ? activeItem : undefined}
              id={`${id}-option-${index}`}
              key={option.value}
              role="option"
              aria-selected={option.value === value}
              data-active={index === activeIndex}
              className={s.option}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(option)}
            >
              <span>{option.label}</span>
              {option.value === value && <Check size={16} aria-hidden="true" />}
            </div>
          ))}
        </DropdownPanel>
      )}
    </div>
  );
}
