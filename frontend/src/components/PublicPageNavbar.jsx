import PlatformNavbar from './PlatformNavbar'
import PreferenceControls from './PreferenceControls'

export default function PublicPageNavbar() {
  return (
    <PlatformNavbar className="public-page-navbar" homeHref="/dashboard.html">
      <PreferenceControls />
    </PlatformNavbar>
  )
}
