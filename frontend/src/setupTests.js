import '@testing-library/jest-dom/vitest'
import { esquecerMiniaturas } from './componentes/Midia'
import { esquecerTudo } from './rascunhoOcorrencia'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'
afterEach(() => { cleanup(); localStorage.clear(); esquecerTudo(); esquecerMiniaturas() })
// jsdom não tem URL.createObjectURL (fotos e vídeos das pessoas)
if (!URL.createObjectURL) URL.createObjectURL = () => 'blob:teste'
if (!URL.revokeObjectURL) URL.revokeObjectURL = () => {}
