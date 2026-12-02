import { createContext, ReactNode, useContext } from 'react';

interface VisualizerRouteVisibilityValue {
  isRouteVisible: boolean;
  activationToken: number;
}

const VisualizerRouteVisibilityContext = createContext<VisualizerRouteVisibilityValue>({
  isRouteVisible: true,
  activationToken: 0,
});

export function VisualizerRouteVisibilityProvider({
  value,
  children,
}: {
  value: VisualizerRouteVisibilityValue;
  children: ReactNode;
}): ReactNode {
  return (
    <VisualizerRouteVisibilityContext.Provider value={value}>{children}</VisualizerRouteVisibilityContext.Provider>
  );
}

export function useVisualizerRouteVisibility(): VisualizerRouteVisibilityValue {
  return useContext(VisualizerRouteVisibilityContext);
}
