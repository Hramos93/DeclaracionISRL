import { useCallback, useEffect, useMemo, useState } from 'react';
import { PinLoginView } from './components/auth/PinLoginView';
import { MobileShell, type ActiveTab } from './components/layout/MobileShell';
import {
  activarProyecto,
  createProyecto,
  deleteFactura,
  deleteProyecto,
  discardStagedReceipt,
  extractReceiptFile,
  fetchAuthStatus,
  fetchDashboardMensual,
  fetchFacturas,
  fetchProyectos,
  fetchTasaBcvStatus,
  getReceiptPreviewUrl,
  loginWithPin,
  logoutSession,
  parseQrFactura,
  refreshTasaBcv,
  saveFactura,
  updateFactura
} from './services/apiClient';
import {
  enqueueOfflineReceipt,
  listOfflineReceipts,
  removeOfflineReceipt
} from './utils/offlineQueue';
import type {
  ColorCajita,
  DashboardMensualResponse,
  EstadoFactura,
  FacturaExtraida,
  FacturaGuardada,
  ProyectoFiscal,
  RegimenIvaEmpresa,
  RubroGasto,
  UsuarioPerfil
} from './types/factura';
import { CapturaView } from './views/CapturaView';
import { DashboardMensualView } from './views/DashboardMensualView';
import { HomeProyectosView } from './views/HomeProyectosView';
import { IslrAnualView } from './views/IslrAnualView';
import { RevisionAsistidaView } from './views/RevisionAsistidaView';

export function App() {
  const now = new Date();
  const [activeTab, setActiveTab] = useState<ActiveTab>('home');

  // Seguridad Cloud (SEC-01) y Resiliencia Offline (SWE-03)
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);
  const [isLoggingIn, setIsLoggingIn] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [offlineQueuedCount, setOfflineQueuedCount] = useState<number>(0);

  // Proyectos Fiscales ("Cajitas" con Contribuyente, Responsable y Carpeta Aislada)
  const [proyectos, setProyectos] = useState<ProyectoFiscal[]>([]);
  const [isProjectBusy, setIsProjectBusy] = useState(false);
  const [projectError, setProjectError] = useState<string | null>(null);

  const activeProject = useMemo(
    () => proyectos.find((p) => p.activo_en_sesion) ?? proyectos[0] ?? null,
    [proyectos]
  );

  // Perfil equivalente del contribuyente titular de la cajita activa para el validador SENIAT
  const activeOwnerProfile = useMemo<UsuarioPerfil | null>(() => {
    if (!activeProject) return null;
    return {
      id: activeProject.id,
      nombre_completo: activeProject.nombre_contribuyente,
      tipo_documento: activeProject.tipo_documento,
      cedula_base: activeProject.cedula_base,
      rif_fiscal: activeProject.rif_fiscal,
      tiene_pin: activeProject.tiene_pin,
      es_principal: true,
      activo_en_sesion: true
    };
  }, [activeProject]);

  // Estado de extracción / revisión asistida
  const [isExtracting, setIsExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [draft, setDraft] = useState<FacturaExtraida | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [stagedToken, setStagedToken] = useState<string | undefined>(undefined);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [mimeType, setMimeType] = useState<string>('image/jpeg');
  const [tasaBcv, setTasaBcv] = useState<string>('');
  const [tasaBcvDisponible, setTasaBcvDisponible] = useState<boolean>(false);
  const [tasaBcvMensaje, setTasaBcvMensaje] = useState<string | null>(null);
  const [isRefreshingTasa, setIsRefreshingTasa] = useState<boolean>(false);
  const [tasaHoyDisponible, setTasaHoyDisponible] = useState<boolean>(false);
  const [tasaHoyTexto, setTasaHoyTexto] = useState<string | null>(null);
  const [motorOcrUsado, setMotorOcrUsado] = useState<string | null>(null);
  const [posibleDuplicada, setPosibleDuplicada] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Estado del Dashboard Mensual
  const [anio, setAnio] = useState<number>(now.getFullYear());
  const [mes, setMes] = useState<number>(now.getMonth() + 1);
  const [quincena, setQuincena] = useState<number>(0);
  const [categoriaFiltro, setCategoriaFiltro] = useState<RubroGasto | null>(null);
  const [estadoFiltro, setEstadoFiltro] = useState<EstadoFactura | null>(null);
  const [statusToast, setStatusToast] = useState<string | null>(null);
  const [dashboard, setDashboard] = useState<DashboardMensualResponse | null>(null);
  const [facturas, setFacturas] = useState<FacturaGuardada[]>([]);
  const [isLoadingDashboard, setIsLoadingDashboard] = useState(false);

  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
    now.getDate()
  ).padStart(2, '0')}`;

  const checkTodayBcvStatus = useCallback(async () => {
    try {
      const st = await fetchTasaBcvStatus(todayIso);
      setTasaHoyDisponible(st.disponible);
      if (st.disponible && st.tasa) {
        const suffix = st.es_proximo_dia_habil
          ? `próx. hábil ${st.tasa.fecha_valor}`
          : st.tasa.fecha_valor;
        setTasaHoyTexto(`BCV: ${Number(st.tasa.usd_bs).toFixed(2)} Bs./USD (${suffix})`);
      } else {
        setTasaHoyTexto(null);
      }
    } catch {
      // Silencioso si el backend aún no está iniciado
    }
  }, [todayIso]);

  const loadProyectosData = useCallback(async () => {
    try {
      const list = await fetchProyectos();
      setProyectos(list);
    } catch {
      // Silencioso si el backend local aún no está iniciado
    }
  }, []);

  const loadDashboardData = useCallback(async () => {
    setIsLoadingDashboard(true);
    try {
      const [dashResp, listResp] = await Promise.all([
        fetchDashboardMensual({ anio, mes, quincena, categoria: categoriaFiltro }),
        fetchFacturas({
          anio,
          mes,
          quincena,
          categoria: categoriaFiltro,
          estado: estadoFiltro
        })
      ]);
      setDashboard(dashResp);
      setFacturas(listResp);
      const hasLegacySeedInvoice = listResp.some((f) => Number(f.tasa_bcv_aplicada) < 100);
      if (hasLegacySeedInvoice) {
        setTasaHoyDisponible(false);
      } else {
        await checkTodayBcvStatus();
      }
    } catch {
      // Si el backend aún no está levantado en local, mantiene estado limpio sin romper UI
    } finally {
      setIsLoadingDashboard(false);
    }
  }, [anio, mes, quincena, categoriaFiltro, estadoFiltro, checkTodayBcvStatus]);

  const refreshOfflineCount = useCallback(async () => {
    const queued = await listOfflineReceipts();
    setOfflineQueuedCount(queued.length);
  }, []);

  useEffect(() => {
    void refreshOfflineCount();
    void (async () => {
      try {
        const st = await fetchAuthStatus();
        setAuthRequired(st.auth_required);
        setAuthenticated(st.authenticated);
      } catch {
        // Modo local offline
      }
    })();

    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [refreshOfflineCount]);

  useEffect(() => {
    if (authenticated) {
      void loadProyectosData();
      void loadDashboardData();
    }
  }, [authenticated, loadProyectosData, loadDashboardData]);

  // Verifica en SQLite si la fecha de emisión de la factura en revisión ya tiene tasa BCV
  const draftFechaEmision = draft?.fecha_emision;
  useEffect(() => {
    if (!draftFechaEmision || !/^\d{4}-\d{2}-\d{2}$/.test(draftFechaEmision)) return;
    let active = true;
    void (async () => {
      try {
        const st = await fetchTasaBcvStatus(draftFechaEmision);
        if (!active) return;
        setTasaBcvDisponible(st.disponible);
        setTasaBcvMensaje(st.mensaje);
        if (st.tasa) {
          setTasaBcv(Number(st.tasa.usd_bs).toFixed(4));
        }
      } catch {
        // Mantiene edición manual disponible
      }
    })();
    return () => {
      active = false;
    };
  }, [draftFechaEmision]);

  const handleSelectTab = (tab: ActiveTab) => {
    if (tab !== 'home' && proyectos.length === 0) {
      setStatusToast(
        '📦 Primero crea una Cajita de Proyecto (Contribuyente y Responsable) en Inicio.'
      );
      setActiveTab('home');
      return;
    }
    setActiveTab(tab);
  };

  const handleCreateProject = async (params: {
    nombre_proyecto: string;
    nombre_contribuyente: string;
    tipo_documento: string;
    cedula_contribuyente: string;
    nombre_responsable: string;
    regimen_iva: RegimenIvaEmpresa;
    color_cajita: ColorCajita;
    pin?: string;
  }) => {
    setIsProjectBusy(true);
    setProjectError(null);
    try {
      const created = await createProyecto(params);
      setQuincena(created.regimen_iva === 'especial_quincenal' ? 1 : 0);
      setDraft(null);
      setEditingId(null);
      setStagedToken(undefined);
      await loadProyectosData();
      await loadDashboardData();
      setStatusToast(`📦 Cajita "${created.nombre_proyecto}" lista.`);
      setActiveTab('captura');
    } catch (err) {
      setProjectError(
        err instanceof Error ? err.message : 'No se pudo crear la cajita del proyecto.'
      );
      throw err;
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleSelectProject = async (project: ProyectoFiscal, pin?: string) => {
    setIsProjectBusy(true);
    setProjectError(null);
    try {
      if (project.id !== activeProject?.id || pin) {
        const defaultQ =
          (project.tipo_documento === 'J' || project.tipo_documento === 'G') &&
          project.regimen_iva === 'especial_quincenal'
            ? 1
            : 0;
        setQuincena(defaultQ);
        await activarProyecto({ projectId: project.id, pin });
        setDraft(null);
        setEditingId(null);
        setStagedToken(undefined);
        await loadProyectosData();
        await loadDashboardData();
      }
      setStatusToast(null);
      const nextView: ActiveTab =
        project.cantidad_facturas > 0 ? 'dashboard' : 'captura';
      setActiveTab(nextView);
    } catch (err) {
      setProjectError(
        err instanceof Error ? err.message : 'No se pudo abrir la cajita seleccionada.'
      );
      throw err;
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleDeleteCurrentEmptyProject = async () => {
    if (!activeProject || activeProject.cantidad_facturas > 0) return;
    setIsProjectBusy(true);
    setProjectError(null);
    try {
      await deleteProyecto(activeProject.id);
      setDraft(null);
      setEditingId(null);
      setStagedToken(undefined);
      await loadProyectosData();
      await loadDashboardData();
      setActiveTab('home');
      setStatusToast('🗑️ Cajita vacía eliminada.');
    } catch (err) {
      setStatusToast(
        err instanceof Error ? err.message : 'No se pudo eliminar la cajita del proyecto.'
      );
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleRefreshTasaForDate = async (fechaIso: string) => {
    setIsRefreshingTasa(true);
    setSaveError(null);
    try {
      const st = await refreshTasaBcv(fechaIso);
      setTasaBcvDisponible(st.disponible);
      setTasaBcvMensaje(st.mensaje);
      if (st.tasa) {
        setTasaBcv(Number(st.tasa.usd_bs).toFixed(4));
      }
      await loadDashboardData();
    } catch (err) {
      setSaveError(
        err instanceof Error ? err.message : 'No se pudo sincronizar la tasa oficial del BCV.'
      );
    } finally {
      setIsRefreshingTasa(false);
    }
  };

  const handleRefreshTasaHoy = async () => {
    setIsRefreshingTasa(true);
    try {
      await refreshTasaBcv(todayIso);
      await checkTodayBcvStatus();
      await loadDashboardData();
    } finally {
      setIsRefreshingTasa(false);
    }
  };

  const handleUploadFile = async (file: File, localPreviewUrl: string | null) => {
    if (!activeProject) {
      setStatusToast('📦 Primero crea o abre una Cajita de Proyecto en Inicio.');
      setActiveTab('home');
      return;
    }

    setIsExtracting(true);
    setExtractError(null);
    setSaveError(null);

    if (!navigator.onLine && !file.name.startsWith('__demo_')) {
      await enqueueOfflineReceipt(file);
      await refreshOfflineCount();
      setStatusToast(
        '📴 Sin señal móvil: foto guardada en la cola segura de tu teléfono para procesarla al volver la conexión.'
      );
      setIsExtracting(false);
      return;
    }

    try {
      const preview = await extractReceiptFile(file);
      setDraft(preview.factura);
      setEditingId(null);
      setStagedToken(preview.staged_token);
      setMimeType(preview.mime_type);
      setTasaBcv(Number(preview.tasa_bcv_sugerida).toFixed(4));
      setTasaBcvDisponible(Boolean(preview.tasa_bcv_disponible));
      setTasaBcvMensaje(
        preview.tasa_bcv_disponible
          ? preview.tasa_es_proximo_dia_habil
            ? `Fin de semana / feriado: tasa BCV próx. día hábil (${preview.fecha_tasa_bcv}).`
            : `Tasa BCV oficial guardada (${preview.fecha_tasa_bcv}).`
          : 'Tasa BCV de esta fecha aún no sincronizada.'
      );
      setMotorOcrUsado(preview.motor_ocr_usado ?? null);
      setPosibleDuplicada(preview.posible_duplicada);
      const enhancedServerUrl = getReceiptPreviewUrl({ stagedToken: preview.staged_token });
      if (enhancedServerUrl && localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
      }
      setPreviewUrl(enhancedServerUrl ?? localPreviewUrl);
      setActiveTab('revision');
    } catch (err) {
      if (err instanceof TypeError && !file.name.startsWith('__demo_')) {
        await enqueueOfflineReceipt(file);
        await refreshOfflineCount();
        setStatusToast(
          '📴 Conexión interrumpida: comprobante resguardado en cola offline de tu teléfono.'
        );
      } else {
        setExtractError(
          err instanceof Error ? err.message : 'Error inesperado al extraer factura.'
        );
      }
    } finally {
      setIsExtracting(false);
    }
  };

  const handleProcessNextOffline = async () => {
    const items = await listOfflineReceipts();
    const first = items[0];
    if (!first) return;
    const restored = new File([first.blob], first.filename, { type: first.mimeType });
    const localUrl = restored.type.startsWith('image/') ? URL.createObjectURL(restored) : null;
    await removeOfflineReceipt(first.id);
    await refreshOfflineCount();
    await handleUploadFile(restored, localUrl);
  };

  const handleScanQrPayload = async (rawQr: string) => {
    if (!activeProject) {
      setStatusToast('📦 Primero crea o abre una Cajita de Proyecto en Inicio.');
      setActiveTab('home');
      return;
    }

    setIsExtracting(true);
    setExtractError(null);
    setSaveError(null);
    try {
      const preview = await parseQrFactura(rawQr);
      setDraft(preview.factura);
      setEditingId(null);
      setStagedToken(preview.staged_token);
      setMimeType(preview.mime_type);
      setTasaBcv(Number(preview.tasa_bcv_sugerida).toFixed(4));
      setTasaBcvDisponible(Boolean(preview.tasa_bcv_disponible));
      setTasaBcvMensaje(
        preview.tasa_bcv_disponible
          ? preview.tasa_es_proximo_dia_habil
            ? `Fin de semana / feriado: tasa BCV próx. día hábil (${preview.fecha_tasa_bcv}).`
            : `Tasa BCV oficial guardada (${preview.fecha_tasa_bcv}).`
          : 'Tasa BCV de esta fecha aún no sincronizada.'
      );
      setMotorOcrUsado(preview.motor_ocr_usado ?? 'qr_seniat_digital');
      setPosibleDuplicada(preview.posible_duplicada);
      setPreviewUrl(getReceiptPreviewUrl({ stagedToken: preview.staged_token }));
      setActiveTab('revision');
    } catch (err) {
      setExtractError(
        err instanceof Error ? err.message : 'No se pudo procesar el código QR fiscal.'
      );
    } finally {
      setIsExtracting(false);
    }
  };

  const handlePinLogin = async (pin: string) => {
    setIsLoggingIn(true);
    setAuthError(null);
    try {
      const st = await loginWithPin(pin);
      setAuthenticated(st.authenticated);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'No se pudo iniciar sesión.');
    } finally {
      setIsLoggingIn(false);
    }
  };

  const handleLogout = async () => {
    await logoutSession();
    setAuthenticated(false);
  };

  const handleDiscardDraft = async () => {
    if (stagedToken) {
      try {
        await discardStagedReceipt(stagedToken);
      } catch {
        // Limpieza best-effort del archivo temporal _staged
      }
    }
    setDraft(null);
    setEditingId(null);
    setStagedToken(undefined);
    setSaveError(null);
    setStatusToast('🗑️ Factura no aceptada descartada y eliminada de la bandeja temporal.');
    setActiveTab('captura');
  };

  const handleSubmitFactura = async (targetEstado: EstadoFactura) => {
    if (!draft) return;
    setIsSaving(true);
    setSaveError(null);
    try {
      const payloadFactura: FacturaExtraida = {
        ...draft,
        estado: targetEstado
      };
      const saved = editingId
        ? await updateFactura({
            id: editingId,
            factura: payloadFactura,
            tasaBcvOverride: tasaBcv
          })
        : await saveFactura({
            factura: payloadFactura,
            stagedToken,
            tasaBcvOverride: tasaBcv
          });

      const [yr, mo] = saved.fecha_emision.split('-').map(Number);
      if (yr && mo) {
        setAnio(yr);
        setMes(mo);
      }
      setDraft(null);
      setEditingId(null);
      setStagedToken(undefined);
      setStatusToast(
        saved.estado === 'confirmada'
          ? `Factura #${saved.numero_factura} confirmada en "${activeProject?.nombre_proyecto ?? 'Proyecto'}" (+Bs. ${saved.iva_deducible_bs} IVA).`
          : `Factura #${saved.numero_factura} guardada en estado "Por Revisar".`
      );
      await Promise.all([loadProyectosData(), loadDashboardData()]);
      setActiveTab('dashboard');
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'No se pudo guardar la factura.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleEditExisting = (f: FacturaGuardada) => {
    setEditingId(f.id);
    setStagedToken(undefined);
    setMotorOcrUsado(null);
    setPosibleDuplicada(false);
    setSaveError(null);
    setMimeType(f.comprobante_mime_type);
    setTasaBcv(Number(f.tasa_bcv_aplicada).toFixed(4));
    setPreviewUrl(getReceiptPreviewUrl({ facturaId: f.id }));
    setDraft({
      rif_emisor: f.rif_emisor,
      razon_social_emisor: f.razon_social_emisor,
      numero_factura: f.numero_factura,
      numero_factura_afectada: f.numero_factura_afectada ?? null,
      numero_control: f.numero_control,
      serial_maquina_fiscal: f.serial_maquina_fiscal,
      tipo_documento: f.tipo_documento,
      fecha_emision: f.fecha_emision,
      cliente_nombre: f.cliente_nombre ?? null,
      cliente_documento: f.cliente_documento ?? null,
      categoria_slug: f.categoria_slug,
      items: f.items,
      monto_exento: f.monto_exento,
      base_imponible_16: f.base_imponible_16,
      iva_16: f.iva_16,
      base_imponible_8: f.base_imponible_8,
      iva_8: f.iva_8,
      total_bs: f.total_bs,
      base_igtf_bs: f.base_igtf_bs,
      igtf_3_bs: f.igtf_3_bs,
      confianza_ocr: '1.00',
      estado: f.estado,
      diferencia_cuadre_bs: f.diferencia_cuadre_bs,
      motivos_revision: f.motivos_revision
    });
    setActiveTab('revision');
  };

  const handleDeleteExisting = async (facturaId: string) => {
    try {
      await deleteFactura(facturaId);
      setStatusToast('Comprobante eliminado correctamente.');
      await Promise.all([loadProyectosData(), loadDashboardData()]);
    } catch (err) {
      setStatusToast(err instanceof Error ? err.message : 'No se pudo eliminar el comprobante.');
    }
  };

  if (authRequired && !authenticated) {
    return (
      <PinLoginView
        isSubmitting={isLoggingIn}
        errorMessage={authError}
        onLogin={handlePinLogin}
      />
    );
  }

  return (
    <MobileShell
      activeTab={activeTab}
      onSelectTab={handleSelectTab}
      onBackToHome={() => {
        setProjectError(null);
        setActiveTab('home');
      }}
      onDeleteEmptyProject={() => void handleDeleteCurrentEmptyProject()}
      onOpenPendingReview={() => {
        setEstadoFiltro('revisar');
        setActiveTab('dashboard');
      }}
      pendingReviewCount={dashboard?.cantidad_por_revisar ?? 0}
      hasActiveDraft={draft !== null}
      isOnline={isOnline}
      authRequired={authRequired}
      onLogout={() => void handleLogout()}
      activeProject={activeProject}
    >
      {statusToast && (
        <div
          role="status"
          aria-live="polite"
          className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-950"
        >
          <span>{statusToast}</span>
          <button
            type="button"
            onClick={() => setStatusToast(null)}
            aria-label="Cerrar notificación"
            className="rounded-lg px-2 py-1 text-emerald-800 hover:bg-emerald-100"
          >
            ✕
          </button>
        </div>
      )}

      {activeTab === 'home' && (
        <HomeProyectosView
          proyectos={proyectos}
          activeProject={activeProject}
          isBusy={isProjectBusy}
          errorMessage={projectError}
          onCreateProject={handleCreateProject}
          onSelectProject={handleSelectProject}
        />
      )}

      {activeTab === 'captura' && (
        <CapturaView
          isExtracting={isExtracting}
          errorMessage={extractError}
          offlineQueuedCount={offlineQueuedCount}
          isOnline={isOnline}
          onProcessNextOffline={handleProcessNextOffline}
          onUploadFile={handleUploadFile}
          onScanQrPayload={handleScanQrPayload}
        />
      )}

      {activeTab === 'revision' && (
        <RevisionAsistidaView
          draft={draft}
          editingId={editingId}
          previewImageUrl={previewUrl}
          mimeType={mimeType}
          tasaBcv={tasaBcv}
          tasaBcvDisponible={tasaBcvDisponible}
          tasaBcvMensaje={tasaBcvMensaje}
          isRefreshingTasa={isRefreshingTasa}
          motorOcrUsado={motorOcrUsado}
          posibleDuplicada={posibleDuplicada}
          isSaving={isSaving}
          saveError={saveError}
          activeUser={activeOwnerProfile}
          activeProject={activeProject}
          onOpenProfileModal={() => setActiveTab('home')}
          onDiscardDraft={handleDiscardDraft}
          onChangeDraft={setDraft}
          onChangeTasaBcv={setTasaBcv}
          onRefreshTasaBcv={handleRefreshTasaForDate}
          onSubmitFactura={handleSubmitFactura}
          onBackToCapture={() => setActiveTab('captura')}
        />
      )}

      {activeTab === 'dashboard' && (
        <DashboardMensualView
          anio={anio}
          mes={mes}
          quincena={quincena}
          isEmpresaJuridica={
            activeProject?.tipo_documento === 'J' || activeProject?.tipo_documento === 'G'
          }
          categoriaFiltro={categoriaFiltro}
          estadoFiltro={estadoFiltro}
          dashboard={dashboard}
          facturas={facturas}
          isLoading={isLoadingDashboard}
          tasaHoyDisponible={tasaHoyDisponible}
          tasaHoyTexto={tasaHoyTexto}
          isRefreshingTasaHoy={isRefreshingTasa}
          onRefreshTasaHoy={handleRefreshTasaHoy}
          onChangePeriodo={(y, m) => {
            setAnio(y);
            setMes(m);
          }}
          onChangeQuincena={setQuincena}
          onChangeCategoria={setCategoriaFiltro}
          onChangeEstado={setEstadoFiltro}
          onEditFactura={handleEditExisting}
          onDeleteFactura={handleDeleteExisting}
        />
      )}

      {activeTab === 'islr' && (
        <IslrAnualView anio={anio} onChangeAnio={setAnio} />
      )}
    </MobileShell>
  );
}

export default App;
