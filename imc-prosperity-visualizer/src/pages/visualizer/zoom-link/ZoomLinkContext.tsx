import { createContext, ReactNode, useCallback, useContext, useMemo, useRef } from 'react';

import { clampZoomWindow, type ZoomWindow } from './zoomRange.ts';

export type { ZoomWindow } from './zoomRange.ts';

export interface LinkPoolSnapshot {
  memberCount: number;
  /** When `memberCount === 0`, this is `null` (undefined / any). Otherwise the shared timeline (0–100%). */
  timeline: ZoomWindow | null;
  /** Series / plot name → visible. Empty when `memberCount === 0`. */
  plotStates: Record<string, boolean>;
}

export interface LinkMemberSnapshot {
  timeline: ZoomWindow;
  plots: Record<string, boolean>;
}

export interface LinkMemberHandlers {
  onTimeline: (z: ZoomWindow) => void;
  onPlots: (plots: Record<string, boolean>) => void;
}

export interface ZoomLinkApi {
  getSnapshot: () => LinkPoolSnapshot;
  joinPool: (memberId: string, snapshot: LinkMemberSnapshot, handlers: LinkMemberHandlers) => void;
  leavePool: (memberId: string) => void;
  publishTimeline: (memberId: string, z: ZoomWindow) => void;
  /** Merges `delta` into the pool plot map, then notifies other members. */
  publishPlots: (memberId: string, delta: Record<string, boolean>) => void;
  subscribe: (fn: (s: LinkPoolSnapshot) => void) => () => void;
}

function mergePlotsJoinNonEmpty(
  poolPlots: Record<string, boolean>,
  thingPlots: Record<string, boolean>,
): { pool: Record<string, boolean>; forThing: Record<string, boolean> } {
  const newPool = { ...poolPlots };
  const forThing: Record<string, boolean> = { ...thingPlots };
  for (const [k, v] of Object.entries(poolPlots)) {
    if (Object.prototype.hasOwnProperty.call(thingPlots, k)) {
      forThing[k] = v;
    }
  }
  for (const [k, v] of Object.entries(thingPlots)) {
    if (!Object.prototype.hasOwnProperty.call(newPool, k)) {
      newPool[k] = v;
    }
  }
  return { pool: newPool, forThing };
}

const ZoomLinkContext = createContext<ZoomLinkApi | null>(null);

export function ZoomLinkProvider({ children }: { children: ReactNode }): ReactNode {
  const membersRef = useRef(new Map<string, LinkMemberHandlers>());
  const timelineRef = useRef<ZoomWindow | null>(null);
  const plotStatesRef = useRef<Record<string, boolean>>({});
  const subscribersRef = useRef(new Set<(s: LinkPoolSnapshot) => void>());

  const getSnapshot = useCallback((): LinkPoolSnapshot => {
    const memberCount = membersRef.current.size;
    return {
      memberCount,
      timeline: memberCount === 0 ? null : timelineRef.current,
      plotStates: memberCount === 0 ? {} : { ...plotStatesRef.current },
    };
  }, []);

  const notifySubscribers = useCallback((): void => {
    const snap = getSnapshot();
    subscribersRef.current.forEach(fn => {
      fn(snap);
    });
  }, [getSnapshot]);

  const joinPool = useCallback(
    (memberId: string, snapshot: LinkMemberSnapshot, handlers: LinkMemberHandlers): void => {
      const members = membersRef.current;
      const wasEmpty = members.size === 0;
      const clampedTimeline = clampZoomWindow(snapshot.timeline.start, snapshot.timeline.end);

      if (wasEmpty) {
        timelineRef.current = clampedTimeline;
        plotStatesRef.current = { ...snapshot.plots };
      } else {
        const poolT = timelineRef.current ?? clampedTimeline;
        handlers.onTimeline(poolT);
        const merged = mergePlotsJoinNonEmpty(plotStatesRef.current, snapshot.plots);
        plotStatesRef.current = merged.pool;
        handlers.onPlots(merged.forThing);
      }

      members.set(memberId, handlers);
      notifySubscribers();
    },
    [notifySubscribers],
  );

  const leavePool = useCallback(
    (memberId: string): void => {
      const members = membersRef.current;
      if (!members.has(memberId)) {
        return;
      }
      members.delete(memberId);
      if (members.size === 0) {
        timelineRef.current = null;
        plotStatesRef.current = {};
      }
      notifySubscribers();
    },
    [notifySubscribers],
  );

  const publishTimeline = useCallback(
    (memberId: string, z: ZoomWindow): void => {
      if (membersRef.current.size === 0) {
        return;
      }
      const next = clampZoomWindow(z.start, z.end);
      timelineRef.current = next;
      membersRef.current.forEach((h, id) => {
        if (id !== memberId) {
          h.onTimeline(next);
        }
      });
      notifySubscribers();
    },
    [notifySubscribers],
  );

  const publishPlots = useCallback(
    (memberId: string, delta: Record<string, boolean>): void => {
      if (membersRef.current.size === 0) {
        return;
      }
      plotStatesRef.current = { ...plotStatesRef.current, ...delta };
      const merged = { ...plotStatesRef.current };
      membersRef.current.forEach((h, id) => {
        if (id !== memberId) {
          h.onPlots(merged);
        }
      });
      notifySubscribers();
    },
    [notifySubscribers],
  );

  const subscribe = useCallback((fn: (s: LinkPoolSnapshot) => void): (() => void) => {
    subscribersRef.current.add(fn);
    return () => {
      subscribersRef.current.delete(fn);
    };
  }, []);

  const api = useMemo<ZoomLinkApi>(
    () => ({
      getSnapshot,
      joinPool,
      leavePool,
      publishTimeline,
      publishPlots,
      subscribe,
    }),
    [getSnapshot, joinPool, leavePool, publishTimeline, publishPlots, subscribe],
  );

  return <ZoomLinkContext.Provider value={api}>{children}</ZoomLinkContext.Provider>;
}

export function useZoomLink(): ZoomLinkApi | null {
  return useContext(ZoomLinkContext);
}
