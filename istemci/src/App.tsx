import { Route, Routes } from 'react-router'

export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <main className="sayfa">
            <h1>Budgie</h1>
            <p>Kişisel bütçe takibi</p>
          </main>
        }
      />
    </Routes>
  )
}
