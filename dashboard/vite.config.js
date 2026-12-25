import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  // The API only accepts requests from port 3000, so stop if it is taken instead of moving to another port.
  server: { port: 3000, strictPort: true },
});
