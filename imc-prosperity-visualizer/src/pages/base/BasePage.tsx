import { Box, Center, Loader, Stack, Text } from '@mantine/core';
import { ReactNode, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { HomePage } from '../home/HomePage.tsx';
import { VisualizerPage } from '../visualizer/VisualizerPage.tsx';
import { ColorSchemeSwitch } from './ColorSchemeSwitch.tsx';
import { Header } from './Header.tsx';

type PageKey = 'home' | 'visualizer';

function PageLoadingState({ label }: { label: string }): ReactNode {
  return (
    <Center py="xl">
      <Stack align="center" gap="xs">
        <Loader size="sm" />
        <Text c="dimmed" size="sm">
          {label}
        </Text>
      </Stack>
    </Center>
  );
}

export function BasePage(): ReactNode {
  const { pathname } = useLocation();
  const activePage: PageKey = pathname === '/visualizer' ? 'visualizer' : 'home';
  const [mountedPages, setMountedPages] = useState<Record<PageKey, boolean>>({
    home: activePage === 'home',
    visualizer: activePage === 'visualizer',
  });
  const [loadingPage, setLoadingPage] = useState<PageKey | null>(null);
  const [visualizerActivationToken, setVisualizerActivationToken] = useState(0);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    if (mountedPages[activePage]) {
      setLoadingPage(null);
      return;
    }
    setLoadingPage(activePage);
    const frameId = requestAnimationFrame(() => {
      setMountedPages(current => ({
        ...current,
        [activePage]: true,
      }));
    });
    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [activePage, mountedPages]);

  useEffect(() => {
    if (loadingPage === null) {
      return;
    }
    if (!mountedPages[loadingPage]) {
      return;
    }
    const frameId = requestAnimationFrame(() => {
      setLoadingPage(current => (current === loadingPage ? null : current));
    });
    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [loadingPage, mountedPages]);

  useEffect(() => {
    if (activePage !== 'visualizer' || !mountedPages.visualizer) {
      return;
    }
    const frameId = requestAnimationFrame(() => {
      setVisualizerActivationToken(current => current + 1);
    });
    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [activePage, mountedPages.visualizer]);

  return (
    <>
      <Header />

      {mountedPages.home || activePage === 'home' ? (
        <Box
          style={{
            display: activePage === 'home' ? 'block' : 'none',
          }}
          aria-hidden={activePage !== 'home'}
        >
          {loadingPage === 'home' ? <PageLoadingState label="Preparing Home..." /> : <HomePage isRouteVisible={activePage === 'home'} />}
        </Box>
      ) : null}

      {mountedPages.visualizer || activePage === 'visualizer' ? (
        <Box
          style={{
            display: activePage === 'visualizer' ? 'block' : 'none',
          }}
          aria-hidden={activePage !== 'visualizer'}
        >
          {loadingPage === 'visualizer' ? (
            <PageLoadingState label="Preparing Visualizer..." />
          ) : (
            <VisualizerPage isRouteVisible={activePage === 'visualizer'} activationToken={visualizerActivationToken} />
          )}
        </Box>
      ) : null}

      <Box m="md">
        <Center>
          <ColorSchemeSwitch />
        </Center>
      </Box>
    </>
  );
}
