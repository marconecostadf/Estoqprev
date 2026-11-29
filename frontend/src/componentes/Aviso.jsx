export default function Aviso({ erro, ok }) {
  if (erro) return <p className="aviso erro" role="alert">{erro}</p>
  if (ok) return <p className="aviso ok" role="status">{ok}</p>
  return null
}
