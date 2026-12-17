import {defineConfig} from 'vite';import react from '@vitejs/plugin-react';
// maps.js/css live in public/assets and are lazy-loaded at runtime
// (see loadMap in main.jsx) so they never block first paint / the bundle.
export default defineConfig({base:'./',plugins:[react()],server:{proxy:{'/api':'http://localhost:8000'}},
build:{target:'es2020',cssCodeSplit:true,chunkSizeWarningLimit:600,sourcemap:false,
rollupOptions:{output:{manualChunks:{react:['react','react-dom']}}}}});
