import { ref, onMounted, onUnmounted } from 'vue'

export function useInfiniteScroll(
  callback: () => Promise<void>,
  options: {
    threshold?: number
    root?: Element | null
    rootMargin?: string
  } = {}
) {
  const {
    threshold = 100,
    root = null,
    rootMargin = '0px'
  } = options

  const target = ref<Element | null>(null)
  const loading = ref(false)
  const hasMore = ref(true)

  const loadMore = async () => {
    if (loading.value || !hasMore.value) return

    loading.value = true
    try {
      await callback()
    } catch (error) {
      console.error('Failed to load more:', error)
    } finally {
      loading.value = false
    }
  }

  const observer = ref<IntersectionObserver>()

  const handleIntersection = (entries: IntersectionObserverEntry[]) => {
    const entry = entries[0]
    if (entry.isIntersecting && hasMore.value && !loading.value) {
      loadMore()
    }
  }

  const setupObserver = () => {
    if (observer.value) {
      observer.value.disconnect()
    }

    observer.value = new IntersectionObserver(handleIntersection, {
      root,
      rootMargin,
      threshold: 0.1
    })

    if (target.value) {
      observer.value.observe(target.value)
    }
  }

  const setTarget = (element: Element | null) => {
    target.value = element
    setupObserver()
  }

  const setHasMore = (value: boolean) => {
    hasMore.value = value
  }

  onMounted(() => {
    setupObserver()
  })

  onUnmounted(() => {
    if (observer.value) {
      observer.value.disconnect()
    }
  })

  return {
    target,
    loading,
    hasMore,
    loadMore,
    setTarget,
    setHasMore
  }
}