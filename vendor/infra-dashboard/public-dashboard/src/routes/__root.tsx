import {TanStackDevtools} from '@tanstack/react-devtools';
import type {QueryClient} from '@tanstack/react-query';
import {ReactQueryDevtoolsPanel} from '@tanstack/react-query-devtools';
import {
  createRootRouteWithContext,
  HeadContent,
  Outlet,
} from '@tanstack/react-router';
import {TanStackRouterDevtoolsPanel} from '@tanstack/react-router-devtools';
import {ThemeProvider} from 'next-themes';
import favicon from '../assets/icon.svg';
import appCss from '../styles/globals.css?url';

export const Route = createRootRouteWithContext<{
  queryClient: QueryClient;
}>()({
  component: RootComponent,
  head: () => ({
    links: [
      {href: appCss, rel: 'stylesheet'},
      {href: favicon, rel: 'icon'},
    ],
    meta: [
      {charSet: 'utf-8'},
      {content: 'width=device-width, initial-scale=1', name: 'viewport'},
      {
        content: import.meta.env.VITE_APP_VERSION || 'development',
        name: 'version',
      },
      {title: import.meta.env.VITE_APP_NAME || 'Package Dashboard'},
    ],
  }),
});

function RootComponent() {
  return (
    <>
      <HeadContent />
      <ThemeProvider attribute="class" disableTransitionOnChange>
        <Outlet />
      </ThemeProvider>
      <TanStackDevtools
        config={{position: 'bottom-right'}}
        plugins={[
          {
            name: 'TanStack Router',
            render: <TanStackRouterDevtoolsPanel />,
          },
          {
            name: 'TanStack Query',
            render: <ReactQueryDevtoolsPanel />,
          },
        ]}
      />
    </>
  );
}
