import { ActionIcon, Box, Collapse, Group, Skeleton, Text, UnstyledButton } from '@mantine/core';
import { IconChevronDown, IconChevronRight } from '@tabler/icons-react';
import { ReactNode, useCallback, useEffect, useRef, useState } from 'react';

const STORAGE_PREFIX = 'imc-prosperity-visualizer:section-collapsed:';

function readCollapsed(sectionId: string): boolean | null {
  try {
    const v = localStorage.getItem(STORAGE_PREFIX + sectionId);
    if (v === null) {
      return null;
    }
    return v === '1';
  } catch {
    return null;
  }
}

function writeCollapsed(sectionId: string, collapsed: boolean): void {
  try {
    localStorage.setItem(STORAGE_PREFIX + sectionId, collapsed ? '1' : '0');
  } catch {
    // ignore quota / private mode
  }
}

export interface CollapsibleGridSectionProps {
  /** Stable id for localStorage (ASCII recommended). */
  sectionId: string;
  title: string;
  children: ReactNode;
}

export function CollapsibleGridSection({ sectionId, title, children }: CollapsibleGridSectionProps): ReactNode {
  const [opened, setOpened] = useState(() => {
    const c = readCollapsed(sectionId);
    return c === null ? true : !c;
  });
  const [hasRendered, setHasRendered] = useState(false);
  const sectionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const c = readCollapsed(sectionId);
    if (c !== null) {
      setOpened(!c);
    }
  }, [sectionId]);

  const toggle = useCallback((): void => {
    setOpened(o => {
      const next = !o;
      writeCollapsed(sectionId, !next);
      return next;
    });
  }, [sectionId]);

  useEffect(() => {
    if (hasRendered) {
      return;
    }
    const node = sectionRef.current;
    if (!node) {
      return;
    }
    const observer = new IntersectionObserver(
      entries => {
        const entry = entries[0];
        if (entry?.isIntersecting) {
          setHasRendered(true);
          observer.disconnect();
        }
      },
      {
        rootMargin: '700px 0px',
      },
    );
    observer.observe(node);
    return () => {
      observer.disconnect();
    };
  }, [hasRendered]);

  return (
    <Box ref={sectionRef}>
      <Group justify="space-between" wrap="nowrap" gap="xs" mb={opened ? 'xs' : 0}>
        <UnstyledButton
          onClick={toggle}
          style={{ flex: 1, textAlign: 'left' }}
          type="button"
          aria-expanded={opened}
        >
          <Group gap={6} wrap="nowrap">
            <ActionIcon component="span" variant="transparent" size="sm" color="gray" aria-hidden tabIndex={-1}>
              {opened ? <IconChevronDown size={18} /> : <IconChevronRight size={18} />}
            </ActionIcon>
            <Text fw={600} size="sm">
              {title}
            </Text>
          </Group>
        </UnstyledButton>
      </Group>
      <Collapse in={opened}>
        {hasRendered ? children : <Skeleton height={320} radius="md" />}
      </Collapse>
    </Box>
  );
}
