import { mascaraTelefone } from '../formatos'

test('máscara do telefone da pessoa: celular, fixo, digitando aos poucos e com 55 na frente', () => {
  expect(mascaraTelefone('')).toBe('')
  expect(mascaraTelefone(null)).toBe('')
  expect(mascaraTelefone('6')).toBe('(6')
  expect(mascaraTelefone('619')).toBe('(61) 9')
  expect(mascaraTelefone('619999')).toBe('(61) 9999')
  expect(mascaraTelefone('6199999')).toBe('(61) 9999-9')
  expect(mascaraTelefone('6133334444')).toBe('(61) 3333-4444')
  expect(mascaraTelefone('61999998888')).toBe('(61) 99999-8888')
  expect(mascaraTelefone('619999988887777')).toBe('(61) 99999-8888')
  expect(mascaraTelefone('5561999998888')).toBe('(61) 99999-8888')
  expect(mascaraTelefone('+55 (61) 99999-8888')).toBe('(61) 99999-8888')
  expect(mascaraTelefone('abc')).toBe('')
})
