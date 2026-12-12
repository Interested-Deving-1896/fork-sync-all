import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {RouterProvider} from '@tanstack/react-router';

import {getRouter} from './router';

const rootElement = document.getElementById('root');
if (!rootElement) throw new Error('Missing #root application mount point');

createRoot(rootElement).render(
  <StrictMode>
    <RouterProvider router={getRouter()} />
  </StrictMode>
);
