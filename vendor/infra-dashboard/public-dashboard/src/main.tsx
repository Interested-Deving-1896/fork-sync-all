import {QueryClientProvider} from '@tanstack/react-query';
import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {RouterProvider} from '@tanstack/react-router';

import {getRouter} from './router';

const router = getRouter();
const queryClient = router.options.context.queryClient;
const rootElement = document.getElementById('root');
if (!rootElement) throw new Error('Missing #root application mount point');

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>
);
