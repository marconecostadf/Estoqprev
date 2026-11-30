import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'
afterEach(() => { cleanup(); localStorage.clear() })
// jsdom não tem URL.createObjectURL (fotos e vídeos das pessoas)
if (!URL.createObjectURL) URL.createObjectURL = () => 'blob:teste'
if (!URL.revokeObjectURL) URL.revokeObjectURL = () => {}
