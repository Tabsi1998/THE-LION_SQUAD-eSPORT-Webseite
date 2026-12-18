// Bewegungs-Features für `LazyMotion` als eigener, nachgeladener Teil (#2417): Seit framer-motion 15 ist domAnimation
// rund 8 kB gzip größer und hätte die Start-Grenze gesprengt. Der Start braucht es erst, wenn das Handy-Menü aufgeht.
export { domAnimation as default } from "framer-motion";
