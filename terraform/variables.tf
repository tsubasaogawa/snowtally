variable "region" {
  type    = string
  default = "ap-northeast-1"
}

variable "alert_email" {
  description = "取得用 Lambda が失敗したときの通知先。null のときはアラームを作らない"
  type        = string
  default     = null
}
