import '@testing-library/jest-dom/vitest'
import { esquecerTudo } from './rascunhoOcorrencia'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'
afterEach(() => { cleanup(); localStorage.clear(); esquecerTudo() })
// jsdom não tem URL.createObjectURL (fotos e vídeos das pessoas)
if (!URL.createObjectURL) URL.createObjectURL = () => 'blob:teste'
if (!URL.revokeObjectURL) URL.revokeObjectURL = () => {}
