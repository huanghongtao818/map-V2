/**
 * 图片URL处理工具函数
 */

import type { MapListItem, MapDetail, MapImageItem } from '@/types/map'

/**
 * 将后端返回的绝对URL转换为相对路径，走前端代理
 * 例如: http://192.168.202.8:8001/media/thumbnails/xxx.jpg -> /media/thumbnails/xxx.jpg
 */
const toRelativeUrl = (url: string): string => {
  try {
    const parsed = new URL(url, window.location.origin)
    return parsed.pathname + parsed.search
  } catch {
    return url
  }
}

/**
 * 判断文件是否为浏览器可显示的图片格式
 */
const isBrowserDisplayable = (url: string): boolean => {
  const displayableExts = ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.svg']
  const lower = url.toLowerCase()
  return displayableExts.some(ext => lower.includes(ext))
}

/**
 * 统一缩略图取图规则
 * 优先使用后端提供的 thumbnail_url（转为相对路径走代理）
 * 其次按约定用 id 规则的缩略图路径
 */
export const getMapImageUrl = (map: MapListItem | MapDetail): string => {
  // 优先使用后端提供的 thumbnail_url，转为相对路径走 Vite 代理
  if (map.thumbnail_url) {
    return toRelativeUrl(map.thumbnail_url)
  }

  // 兜底：按约定用 id 规则的缩略图路径（Vite 代理 /media 到后端）
  return `/media/thumbnails/${map.id}_thumb.jpg`
}

/**
 * 获取地图预览图URL（用于详情页大图显示）
 * 优先用浏览器可显示的原图，否则回退到缩略图
 */
export const getMapOriginalUrl = (map: MapListItem | MapDetail): string => {
  // 如果原图是浏览器可显示的格式（jpg/png等），直接使用
  if (map.map_file_url && isBrowserDisplayable(map.map_file_url)) {
    return toRelativeUrl(map.map_file_url)
  }

  // 原图是 TIFF 等浏览器不支持的格式，回退到缩略图
  if (map.thumbnail_url) {
    return toRelativeUrl(map.thumbnail_url)
  }

  // 兜底到 map_file 字段
  if ((map as any).map_file && isBrowserDisplayable((map as any).map_file)) {
    return `/media/${(map as any).map_file}`
  }

  // 最后兜底：约定路径的缩略图
  return `/media/thumbnails/${map.id}_thumb.jpg`
}

/**
 * 获取多图地图指定页的原图 URL
 */
export const getMapPageImageUrl = (image: MapImageItem): string => {
  if (image.image_url && isBrowserDisplayable(image.image_url)) {
    return toRelativeUrl(image.image_url)
  }
  if (image.thumbnail_url) {
    return toRelativeUrl(image.thumbnail_url)
  }
  return ''
}

/**
 * 获取多图地图指定页的缩略图 URL
 */
export const getMapPageThumbnailUrl = (image: MapImageItem): string => {
  if (image.thumbnail_url) {
    return toRelativeUrl(image.thumbnail_url)
  }
  if (image.image_url) {
    return toRelativeUrl(image.image_url)
  }
  return ''
}

/**
 * 判断地图是否为多图记录
 */
export const isMultiImageMap = (map: MapDetail): boolean => {
  return (map.image_count != null && map.image_count > 1)
    || (map.images && map.images.length > 1)
}
